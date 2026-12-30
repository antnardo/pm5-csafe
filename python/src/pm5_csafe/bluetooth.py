"""Bluetooth link. Needs ``bleak`` (``pip install "pm5-csafe[bluetooth]"``).

Frames are written to characteristic 0x0021, 20 bytes at a time, and replies come from
0x0022, by notification or by reading its value. Three rules make the exchange safe:

- subscribe before the first write;
- join the pieces of a reply until the stop flag;
- accept a reply only if bit 7 of its status has changed and if it speaks of the
  commands that were sent. After a silence, nobody knows which bit to expect, so the
  next frame is preceded by a probe: a harmless read not asked since.

``bleak`` is asynchronous. The link runs it in a thread of its own, so that programs
use USB and Bluetooth in the same way.
"""

import asyncio
import contextlib
import threading
import time
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any, Protocol, Self

from pm5_csafe.commands import Cmd
from pm5_csafe.frame import FrameAssembler, FrameError, chunks, encode
from pm5_csafe.link import LinkBase, Trace
from pm5_csafe.reply import Reply, answers, answers_or_skips, parse


def uuid(short: int) -> str:
    """The full UUID of a PM5 service or characteristic."""
    return f"ce06{short:04x}-43e5-11e4-916c-0800200c9a66"


WRITE = uuid(0x0021)
REPLY = uuid(0x0022)
GENERAL_STATUS = uuid(0x0031)
ADDITIONAL_STATUS_1 = uuid(0x0032)
ADDITIONAL_STATUS_2 = uuid(0x0033)
SAMPLE_RATE = uuid(0x0034)
ADDITIONAL_STROKE = uuid(0x0036)

FRAME_GAP = 0.05
"""Seconds between two frames."""
POLL_STEP = 0.02
PROBES = (Cmd.GET_VERSION, Cmd.GET_SERIAL, Cmd.GET_CADENCE)


class Client(Protocol):
    """The part of ``bleak.BleakClient`` that the link uses."""

    async def disconnect(self) -> Any: ...
    async def start_notify(self, char: str, /, callback: Callable[[Any, bytearray], None]) -> None: ...
    async def read_gatt_char(self, char: str, /) -> bytearray: ...
    async def write_gatt_char(self, char: str, /, data: bytes, response: bool) -> None: ...


Connect = Callable[[str, Callable[[Any], None]], Awaitable[Client]]


def name_matches(advertised: str | None, wanted: str) -> bool:
    """``430000000`` or ``PM5 430000000`` match ``PM5 430000000``, `` Row`` or `` Ski``."""
    full = wanted.strip()
    if not full.startswith("PM5 "):
        full = f"PM5 {full}"
    return advertised is not None and (advertised == full or advertised.startswith(full + " "))


async def _bleak_connect(name: str, on_disconnect: Callable[[Any], None]) -> Client:
    try:
        from bleak import BleakClient, BleakScanner
        from bleak.exc import BleakError
    except ImportError as error:
        raise RuntimeError('bleak is missing: pip install "pm5-csafe[bluetooth]"') from error
    try:
        device = await BleakScanner.find_device_by_filter(
            lambda d, seen: name_matches(seen.local_name or d.name, name), timeout=10.0
        )
        if device is None:
            raise RuntimeError(f"no PM5 named {name!r}: is its Connect screen open, is a phone holding it?")
        client: Client = BleakClient(device, disconnected_callback=on_disconnect)
        await client.connect()  # type: ignore[attr-defined]
    except BleakError as error:
        raise ConnectionError(f"Bluetooth is not available, is it on and allowed? {error}") from error
    return client


class BluetoothLink(LinkBase):
    """A PM5 over Bluetooth, chosen by the number it shows on its Connect screen.

    ``notifications=False`` reads the value of 0x0022 again and again instead of
    subscribing to it, which is the only way the official document describes. ``gap``: seconds
    between two frames.
    """

    def __init__(
        self,
        name: str,
        timeout: float = 2.0,
        notifications: bool = True,
        trace: Trace | None = None,
        connect: Connect = _bleak_connect,
        gap: float = FRAME_GAP,
    ) -> None:
        super().__init__(trace)
        if not name.strip():
            raise ValueError("give the name of the PM5: the first one found may be the neighbour's")
        self._name = name
        self._timeout = timeout
        self._notifications = notifications
        self._connect = connect
        self._gap = gap
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._client: Client | None = None
        self.discarded = 0
        """Valid replies to another question."""
        self.invalid = 0
        """Frames that did not decode."""
        self.probes = 0
        """Times the link had to find its bearings after a silence."""

    # ── the caller's thread ───────────────────────────────────────────────

    def open(self) -> Self:
        if self._client is not None:
            return self
        self._connected = True
        self._assembler = FrameAssembler()
        self._frames: asyncio.Queue[bytes | None] = asyncio.Queue()  # None: link lost
        self._last_value = b""
        self._toggle: bool | None = None
        self._in_step = True
        self._pending: set[int] = set()
        self._last_write = 0.0
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="pm5-csafe", daemon=True)
        self._thread.start()
        try:
            self._run(self._open())
        except BaseException:
            self.close()
            raise
        return self._ready()

    def close(self) -> None:
        if self._loop is None or self._thread is None:
            return
        try:
            if self._client is not None:
                with contextlib.suppress(Exception):  # the link may be gone already
                    self._run(asyncio.wait_for(self._client.disconnect(), 5.0))
        finally:
            self._client = None
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join()
            self._loop.close()
            self._loop = self._thread = None

    def exchange(self, contents: bytes, destination: int | None = None) -> Reply:
        """``destination``: an address, for an extended frame."""
        if self._client is None:
            raise RuntimeError("the link is not open")
        return self._run(self._exchange(contents, destination))

    def send_raw(self, frame: bytes) -> None:
        """Send a frame as it is, wrong ones included, without waiting for a reply."""
        if self._client is None:
            raise RuntimeError("the link is not open")
        self._in_step = False
        self._run(self._write(frame))

    def subscribe(self, characteristic: str, callback: Callable[[bytes], None]) -> None:
        """Receive a rowing characteristic. The callback runs in the link's thread."""
        if self._client is None:
            raise RuntimeError("the link is not open")
        self._run(self._gatt(self._client.start_notify(characteristic, lambda _, d: callback(bytes(d)))))

    def set_sample_rate(self, rate: int) -> None:
        """0: every second, 1: 500 ms, 2: 250 ms, 3: 100 ms."""
        if self._client is None:
            raise RuntimeError("the link is not open")
        if not 0 <= rate <= 3:
            raise ValueError("the rate is 0 to 3")
        self._run(self._gatt(self._client.write_gatt_char(SAMPLE_RATE, bytes((rate,)), response=True)))

    def _run[T](self, work: Coroutine[Any, Any, T]) -> T:
        assert self._loop is not None
        future = asyncio.run_coroutine_threadsafe(work, self._loop)
        try:
            return future.result()
        except BaseException:
            future.cancel()  # Ctrl-C must not leave an exchange running
            raise

    # ── the link's thread ─────────────────────────────────────────────────

    async def _gatt[T](self, operation: Awaitable[T], timeout: float | None = None) -> T:
        try:
            return await asyncio.wait_for(operation, timeout or self._timeout)
        except OSError:  # TimeoutError included
            raise
        except Exception as error:  # BleakError derives from Exception
            raise ConnectionError(f"Bluetooth exchange failed: {error}") from error

    async def _open(self) -> None:
        self._client = await self._connect(self._name, self._on_disconnect)
        if self._notifications:
            await self._gatt(self._client.start_notify(REPLY, self._on_piece))
            return
        # The value already there answers a frame sent before us.
        self._last_value = bytes(await self._gatt(self._client.read_gatt_char(REPLY)))

    def _on_disconnect(self, _client: Any) -> None:
        self._connected = False
        self._frames.put_nowait(None)

    def _on_piece(self, _characteristic: Any, piece: bytearray) -> None:
        self._note("<", bytes(piece))
        for frame in self._assembler.feed(bytes(piece)):
            self._frames.put_nowait(frame)

    async def _exchange(self, contents: bytes, destination: int | None) -> Reply:
        if not self._in_step:
            self.probes += 1
            free = [p for p in PROBES if p not in self._pending]
            if not free:
                self._pending.clear()
                free = list(PROBES)
            await self._ask(bytes((free[0],)), probe=True)
        return await self._ask(contents, destination=destination)

    async def _ask(self, contents: bytes, probe: bool = False, destination: int | None = None) -> Reply:
        while not self._frames.empty():  # arrived before the question
            early = self._frames.get_nowait()
            if early is None:
                raise ConnectionError("the PM5 disconnected")
            self._discard(early)
        self._in_step = False  # until proof of the contrary
        self._pending.update(contents)
        await self._write(encode(contents, destination))
        deadline = time.monotonic() + self._timeout
        while (frame := await self._next_frame(deadline)) is not None:
            try:
                reply = parse(frame)
            except FrameError:
                self.invalid += 1
                self._note("?", frame)
                continue
            if probe:
                # A refusal names no command: it may be about an older frame.
                ours = reply.status.accepted and answers(reply, contents)
            elif self._toggle is None:  # nothing tells an older reply: it must name the commands
                ours = answers(reply, contents)
            else:
                ours = answers_or_skips(reply, contents, self._toggle)
            if not ours:
                self._discard(frame)
                continue
            self._toggle = reply.status.toggle
            self._in_step = True
            self._pending.clear()
            return reply
        raise TimeoutError("no reply from the PM5")

    def _discard(self, frame: bytes) -> None:
        self.discarded += 1
        self._note("x", frame)

    async def _write(self, frame: bytes) -> None:
        if not self._connected or self._client is None:
            raise ConnectionError("the PM5 disconnected")
        wait = self._last_write + self._gap - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        for piece in chunks(frame):
            self._note(">", piece)
            await self._gatt(self._client.write_gatt_char(WRITE, piece, response=True))
        self._last_write = time.monotonic()

    async def _next_frame(self, deadline: float) -> bytes | None:
        while (left := deadline - time.monotonic()) > 0:
            if not self._notifications and self._frames.empty():
                await self._read_again(left)
                continue
            try:
                frame = await asyncio.wait_for(self._frames.get(), left)
            except TimeoutError:
                return None
            if frame is None:
                raise ConnectionError("the PM5 disconnected")
            return frame
        return None

    async def _read_again(self, left: float) -> None:
        assert self._client is not None
        try:
            value = bytes(await self._gatt(self._client.read_gatt_char(REPLY), left))
        except TimeoutError:
            return  # the caller watches the deadline
        if value == self._last_value:
            await asyncio.sleep(min(POLL_STEP, left))
            return
        self._last_value = value
        self._on_piece(None, bytearray(value))
