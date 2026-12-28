"""The ways to a simulated monitor: directly, by the cable, by the radio."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Self

from pm5_csafe.bluetooth import REPLY, SAMPLE_RATE, WRITE, name_matches
from pm5_csafe.fake.monitor import FakePm5
from pm5_csafe.frame import (
    BROADCAST_ADDRESS,
    HOST_ADDRESS,
    MAX_FRAME,
    Frame,
    FrameAssembler,
    FrameError,
    chunks,
    decode,
    encode,
)
from pm5_csafe.link import LinkBase, Trace
from pm5_csafe.reply import Reply, parse
from pm5_csafe.usb import REPORTS, VENDOR_ID

_RESERVED_ADDRESS = 0xFE  # [p. 9]
_ADDRESS_ERROR, _LENGTH_ERROR, _SIZE_ERROR = 123, 166, 384
_ERRORS = {"stuffing": 160, "checksum": 161}  # others: wrong size


class FakeChain:
    """One monitor, or several tied by their network cables. The first one holds the USB.

    A standard frame reaches the first only. An extended one reaches those that have its
    address, or everyone at the broadcast address, which gets no reply [p. 8-9]; the
    silence after a broadcast is [assumed]. A damaged frame is dropped without a word
    [p. 10]; the number then shown on the screen is [shared].
    """

    def __init__(self, first: FakePm5, *others: FakePm5) -> None:
        self.units = (first, *others)
        self._assembler = FrameAssembler()

    def receive(self, report: bytes) -> list[bytes]:
        """A HID report from the host in, the reports it can then read out."""
        number, size = report[0], REPORTS[report[0]]
        replies = [reply for frame in self._assembler.feed(report[1:]) for reply in self.answer(frame)]
        # A reply longer than its report goes on in the next one [assumed].
        return [
            bytes((number,)) + piece.ljust(size, b"\0") for reply in replies for piece in chunks(reply, size)
        ]

    def answer(self, raw: bytes) -> list[bytes]:
        """A frame in, the reply frames out."""
        try:
            frame = self._read(raw)
        except FrameError as fault:
            self.units[0].shown_error = {
                "length": _LENGTH_ERROR,
                "address": _ADDRESS_ERROR,
                **_ERRORS,
            }.get(fault.reason, _SIZE_ERROR)
            return []
        replies = []
        for unit in self._addressed(frame):
            source = unit.address  # before the order, which may change it
            contents = unit.process(frame.contents)
            if contents and frame.destination != BROADCAST_ADDRESS:
                replies.append(_encode_reply(contents, frame.source, source))
        return replies

    def _read(self, raw: bytes) -> Frame:
        if len(raw) > MAX_FRAME:
            raise FrameError("length", f"a frame of {len(raw)} bytes")
        frame = decode(raw)
        if frame.destination == _RESERVED_ADDRESS:
            raise FrameError("address", "FE is reserved")
        return frame

    def _addressed(self, frame: Frame) -> list[FakePm5]:
        if frame.destination is None:
            return [self.units[0]] if self.units[0].accepts_standard_frames else []
        if frame.destination == BROADCAST_ADDRESS:
            return list(self.units)
        return [unit for unit in self.units if unit.address == frame.destination]


def _encode_reply(contents: bytes, destination: int | None = None, source: int = HOST_ADDRESS) -> bytes:
    """A reply too long for a frame loses its last answers, whole [assumed]."""
    while len(contents) > 1:
        try:
            return encode(contents, destination, source)
        except FrameError:
            contents = _without_last(contents)
    return encode(contents, destination, source)


def _without_last(contents: bytes) -> bytes:
    # Only reads make a reply that long, and each one carries its byte count.
    i = last = 1
    while i + 1 < len(contents):
        last = i
        i += 2 + contents[i + 1]
    return contents[:last]


class FakeLink(LinkBase):
    """The shortest way to a ``FakePm5``: no transport, but real frames."""

    def __init__(self, pm: FakePm5 | None = None, trace: Trace | None = None) -> None:
        super().__init__(trace)
        self.pm = pm or FakePm5()

    def exchange(self, contents: bytes) -> Reply:
        frame = encode(contents)
        self._note(">", frame)
        replies = FakeChain(self.pm).answer(frame)
        if not replies:
            raise TimeoutError("no reply from the simulated monitor")
        self._note("<", replies[0])
        return parse(replies[0])


class FakeHid:
    """Stands for the ``hid`` module: pass it as ``UsbLink(hid=...)``.

    Give it a monitor, or a ``FakeChain`` of several."""

    def __init__(self, pm: FakePm5 | FakeChain | None = None, entries: int = 1) -> None:
        self.chain = pm if isinstance(pm, FakeChain) else FakeChain(pm or FakePm5())
        self.pm = self.chain.units[0]
        self.entries = entries
        self.written: list[bytes] = []
        self.to_read: list[bytes] = []
        self.silent = False

    def enumerate(self) -> list[dict[str, Any]]:
        entry = {"vendor_id": VENDOR_ID, "serial_number": self.pm.serial, "path": b"fake"}
        return [
            {"vendor_id": 0x1234, "path": b"other"},
            *({**entry, "usage": u} for u in range(self.entries)),
        ]

    def device(self) -> Self:
        return self

    def open_path(self, path: bytes) -> None:
        if path != b"fake":
            raise OSError("wrong path")

    def close(self) -> None:
        return None

    def write(self, report: bytes) -> int:
        self.written.append(report)
        if not self.silent:
            self.to_read += self.chain.receive(report)
        return len(report)

    def read(self, _size: int, timeout_ms: int) -> list[int]:
        if timeout_ms <= 0 and not self.to_read:
            raise AssertionError("hidapi would wait for ever")
        return list(self.to_read.pop(0)) if self.to_read else []


@dataclass(frozen=True)
class Fault:
    """What becomes of one frame. By default nothing goes wrong."""

    delay: float = 0.0
    reply_lost: bool = False
    frame_lost: bool = False
    piece_lost: int | None = None
    duplicated: bool = False
    corrupted: int | None = None
    disconnects: bool = False


@dataclass
class FakeRadio:
    """A PM5 within Bluetooth reach: pass ``radio.connect`` to ``BluetoothLink``."""

    pm: FakePm5 = field(default_factory=FakePm5)
    faults: dict[int, Fault] = field(default_factory=dict)
    """Rank of a received frame, from 0, to its fault."""
    value: bytes = b""
    """What a read of 0x0022 returns."""
    operations: list[tuple[str, bytes]] = field(default_factory=list)
    _received: int = 0
    _last_answer: float = 0.0
    _callback: Callable[[Any, bytearray], None] | None = None
    _on_disconnect: Callable[[Any], None] | None = None
    _assembler: FrameAssembler = field(default_factory=FrameAssembler)

    async def connect(self, name: str, on_disconnect: Callable[[Any], None]) -> Self:
        if not name_matches(f"PM5 {self.pm.serial} Row", name):
            raise RuntimeError(f"no PM5 named {name!r}")
        self._on_disconnect = on_disconnect
        return self

    async def disconnect(self) -> None:
        self._callback = None

    async def start_notify(self, char: str, callback: Callable[[Any, bytearray], None]) -> None:
        self.operations.append(("subscribe", char.encode()))
        if char == REPLY:
            self._callback = callback

    async def read_gatt_char(self, char: str) -> bytearray:
        assert char == REPLY
        self.operations.append(("read", self.value))
        return bytearray(self.value)

    async def write_gatt_char(self, char: str, data: bytes, response: bool) -> None:
        assert response
        if char == SAMPLE_RATE:
            return
        assert char == WRITE
        if len(data) > 20:
            raise ValueError("more than 20 bytes in one write")
        self.operations.append(("write", bytes(data)))
        for frame in self._assembler.feed(data):
            self._frame(frame)

    def _frame(self, frame: bytes) -> None:
        fault = self.faults.get(self._received, Fault())
        self._received += 1
        loop = asyncio.get_running_loop()
        if fault.disconnects:
            assert self._on_disconnect is not None
            loop.call_soon(self._on_disconnect, self)
            return
        if fault.frame_lost:
            return
        replies = FakeChain(self.pm).answer(frame)
        if not replies:
            return
        reply = bytearray(replies[0])
        if fault.corrupted is not None:
            reply[fault.corrupted] ^= 0x01
        if not fault.reply_lost:
            # A late reply holds back the next ones: they leave in order.
            self._last_answer = max(self._last_answer, loop.time() + fault.delay)
            loop.call_at(self._last_answer, self._answer, bytes(reply), fault)

    def _answer(self, reply: bytes, fault: Fault) -> None:
        pieces = chunks(reply)
        if fault.piece_lost is not None:
            del pieces[fault.piece_lost]
        self.value = b"".join(pieces)
        if fault.duplicated:  # the second copy comes a little later
            asyncio.get_running_loop().call_later(0.02, self._answer, reply, Fault())
        for piece in pieces:
            if self._callback is not None:
                self._callback(None, bytearray(piece))
