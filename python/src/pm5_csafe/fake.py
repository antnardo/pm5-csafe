"""A PM5 in memory, to write and test programs without a rowing machine.

``FakePm5`` answers frame contents. ``FakeLink`` reaches it directly, ``FakeHid``
stands for the ``hid`` module and ``FakeRadio`` for a Bluetooth client: the last two
exercise the real links, with the faults you ask for.

It follows the official document where the document speaks. What it does elsewhere is
marked ASSUMED: do not take it for the behaviour of a real monitor.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Self

from pm5_csafe.bluetooth import REPLY, SAMPLE_RATE, WRITE, name_matches
from pm5_csafe.commands import SHORT, WRAPPERS, Cmd, Pm, Units, Wrapper, split
from pm5_csafe.frame import FrameAssembler, FrameError, chunks, decode, encode
from pm5_csafe.link import LinkBase, Trace
from pm5_csafe.reply import Previous, Reply, State, parse
from pm5_csafe.usb import VENDOR_ID
from pm5_csafe.workouts import Goal, Screen, WorkoutType

DURATION_ERROR = 64
SPLIT_ERROR = 65

# Limits of the public route, tables 18 and 19 of the document.
_LIMITS = {Goal.TIME: (20, 35999), Goal.DISTANCE: (100, 50_000), Goal.CALORIES: (5, 65535)}
_SPLIT_LIMITS = {Goal.TIME: (20, 5400), Goal.DISTANCE: (100, 60_000), Goal.CALORIES: (5, 65535)}

_NEXT_STATE = {
    Cmd.RESET: State.READY,
    Cmd.GO_READY: State.READY,
    Cmd.GO_IDLE: State.IDLE,
    Cmd.GO_HAVE_ID: State.HAVE_ID,
    Cmd.GO_IN_USE: State.IN_USE,
    Cmd.GO_FINISHED: State.FINISHED,
}


class _RefusalError(Exception):
    def __init__(self, previous: Previous, error: int = 0) -> None:
        super().__init__(previous, error)
        self.previous = previous
        self.error = error


@dataclass
class FakePm5:
    """The monitor. Change its measurements at will, or call ``row``."""

    serial: str = "430000000"
    state: State = State.READY
    toggle: bool = False
    seconds: int = 0
    metres: int = 0
    calories: int = 0
    pace_per_500m: int = 0
    strokes_per_minute: int = 0
    watts: int = 0
    heart_rate: int = 0
    refuse: set[int] = field(default_factory=set)
    """Public commands to refuse, to test how a program takes it."""

    goal: tuple[Goal, int] | None = None
    split: tuple[Goal, int] | None = None
    screen: int | None = None
    workout_type: int = int(WorkoutType.JUST_ROW)
    error: int = 0
    _wanted: tuple[Goal, int] | None = field(default=None, repr=False)

    def row(self, seconds: int, metres: int) -> None:
        """Someone rows. Without a programmed workout the PM goes Offline."""
        if self.state is State.READY:
            self.state = State.OFFLINE
        self.seconds += seconds
        self.metres += metres
        self.pace_per_500m = round(500 * seconds / metres) if metres else 0
        self.strokes_per_minute = 24 if metres else 0
        self.watts = round(2.8 * (metres / seconds) ** 3) if seconds else 0

    def press_menu(self) -> None:
        """The Menu button: end of the workout, back to Ready."""
        self.state = State.READY
        self.goal = None

    # ── one frame ─────────────────────────────────────────────────────────

    def process(self, contents: bytes) -> bytes:
        """The contents of a frame in, the contents of the reply out."""
        previous, answer = Previous.OK, b""
        self._wanted = None
        try:
            for code, data in split(contents):
                if code in self.refuse:
                    raise _RefusalError(Previous.REJECTED)
                answer += self._command(code, data)
        except ValueError:  # a command cut short
            previous, answer = Previous.BAD, b""
        except _RefusalError as refusal:
            # A refused frame returns the status alone.
            previous, answer = refusal.previous, b""
            self.error = refusal.error or self.error
        if previous is Previous.OK:  # a refusal leaves bit 7 alone, RESET sets it
            self.toggle = contents == bytes((Cmd.RESET,)) or not self.toggle
        return bytes((self.toggle << 7 | previous | self.state,)) + answer

    def _command(self, code: int, data: bytes) -> bytes:
        if code == Cmd.GET_STATUS:
            return b""
        if code in _NEXT_STATE:
            self._go(Cmd(code))
            return b""
        if code in WRAPPERS:
            inner = b"".join(self._wrapped(code, sub, sub_data) for sub, sub_data in split(data))
            return bytes((code, len(inner))) + inner
        if code >= SHORT:
            value = self._read(code)
            # An unknown command is skipped, the next ones are processed.
            return b"" if value is None else bytes((code, len(value))) + value
        self._write(code, data)
        return bytes((code,))

    def _go(self, command: Cmd) -> None:
        if command is Cmd.GO_FINISHED and self.state not in (State.IN_USE, State.PAUSED):
            raise _RefusalError(Previous.REJECTED)
        if command is Cmd.GO_IDLE and self.state is State.IN_USE:
            raise _RefusalError(Previous.REJECTED)
        if command is Cmd.RESET and self.state in (State.IN_USE, State.PAUSED):
            raise _RefusalError(Previous.REJECTED)  # ASSUMED in PAUSED
        if self.state is State.OFFLINE:
            raise _RefusalError(Previous.REJECTED)  # until Menu, or terminate
        self.state = _NEXT_STATE[command]
        if command is Cmd.RESET:
            self.goal = None  # the split stays
            self.seconds = self.metres = self.calories = 0

    def _read(self, code: int) -> bytes | None:
        def number(value: int, *unit: int) -> bytes:
            return (value & 0xFFFF).to_bytes(2, "little") + bytes(unit)

        minutes, seconds = divmod(self.seconds, 60)
        values = {
            Cmd.GET_VERSION: bytes((22, 2, 5, 0, 0, 0, 0)),
            Cmd.GET_SERIAL: self.serial.encode("ascii"),
            Cmd.GET_TIME: bytes((*divmod(minutes, 60), seconds)),
            Cmd.GET_DISTANCE: number(self.metres, Units.METRES),
            Cmd.GET_CALORIES: number(self.calories),
            Cmd.GET_PACE: number(self.pace_per_500m * 2, Units.SECONDS_PER_KM),
            Cmd.GET_CADENCE: number(self.strokes_per_minute, 0),
            Cmd.GET_POWER: number(self.watts, Units.WATTS),
            Cmd.GET_HEART_RATE: bytes((self.heart_rate,)),
        }
        return values.get(Cmd(code)) if code in Cmd else None

    def _write(self, code: int, data: bytes) -> None:
        if code == Cmd.SET_TIME_GOAL and len(data) == 3:
            self._wanted = Goal.TIME, data[0] * 3600 + data[1] * 60 + data[2]
        elif code == Cmd.SET_DISTANCE_GOAL and len(data) == 3:
            unit = 1000 if data[2] == Units.KILOMETRES else 1
            self._wanted = Goal.DISTANCE, int.from_bytes(data[:2], "little") * unit
        elif code == Cmd.SET_CALORIE_GOAL and len(data) == 2:
            self._wanted = Goal.CALORIES, int.from_bytes(data, "little")
        elif code == Cmd.SET_PROGRAM and self._wanted is not None:
            if self.state is State.OFFLINE:
                raise _RefusalError(Previous.NOT_READY)
            self._check(*self._wanted)
            self.goal = self._wanted

    def _check(self, goal: Goal, amount: int) -> None:
        """SET_PROGRAM checks everything, and a wrong value aborts the whole frame."""
        low, high = _LIMITS[goal]
        if not low <= amount <= high:
            raise _RefusalError(Previous.REJECTED, DURATION_ERROR)
        if self.split is None or self.split[0] is not goal:
            return  # ASSUMED: the split of another kind of workout does not matter
        split, (low, high) = self.split[1], _SPLIT_LIMITS[goal]
        if not low <= split <= high or split > amount or amount > split * 50:
            raise _RefusalError(Previous.REJECTED, SPLIT_ERROR)

    # ── inside a wrapper ──────────────────────────────────────────────────

    def _wrapped(self, wrapper: int, code: int, data: bytes) -> bytes:
        order: Literal["little", "big"] = "little" if wrapper == Wrapper.PUBLIC else "big"
        if code >= SHORT:
            value = self._wrapped_read(code, order)
            return b"" if value is None else bytes((code, len(value))) + value
        if code in (Pm.SET_SPLIT_DURATION, Pm.SET_WORKOUT_DURATION) and len(data) == 5:
            goal = Goal(data[0])
            amount = int.from_bytes(data[1:], order) // (100 if goal is Goal.TIME else 1)
            if code == Pm.SET_SPLIT_DURATION:
                self.split = goal, amount
            else:
                self.goal = goal, amount
        elif code == Pm.SET_WORKOUT_TYPE and data:
            self.workout_type = data[0]
        elif code == Pm.SET_SCREEN_STATE and len(data) == 2:
            self.screen = data[1]
            if self.screen == Screen.TERMINATE:
                self.goal = None
                if self.state is State.OFFLINE:
                    self.state = State.READY  # at once here, 0.2 to 2 s later on a real one
        return bytes((code,))

    def _wrapped_read(self, code: int, order: Literal["little", "big"]) -> bytes | None:
        if code == Pm.GET_ERROR_VALUE:
            value, self.error = self.error, 0  # read once, then cleared
            return value.to_bytes(2, order)
        if code in (Pm.GET_WORK_TIME, Pm.GET_WORK_DISTANCE) and order == "little":
            if code == Pm.GET_WORK_TIME:  # ASSUMED: counts up, even on a time goal
                return (self.seconds * 100).to_bytes(4, order) + b"\x00"
            metres = self.metres
            if self.goal is not None and self.goal[0] is Goal.DISTANCE:
                metres = max(0, self.goal[1] - metres)
            return (metres * 10).to_bytes(4, order) + b"\x00"
        if code == Pm.GET_WORKOUT_TYPE:
            return bytes((self.workout_type,))
        if code == Pm.GET_SCREEN_STATUS:
            return b"\x00"  # nothing pending
        return None


class FakeLink(LinkBase):
    """The shortest way to a ``FakePm5``: no transport, but real frames."""

    def __init__(self, pm: FakePm5 | None = None, trace: Trace | None = None) -> None:
        super().__init__(trace)
        self.pm = pm or FakePm5()

    def exchange(self, contents: bytes) -> Reply:
        frame = encode(contents)
        self._note(">", frame)
        reply = encode(self.pm.process(decode(frame).contents))
        self._note("<", reply)
        return parse(reply)


class FakeHid:
    """Stands for the ``hid`` module: pass it as ``UsbLink(hid=...)``."""

    def __init__(self, pm: FakePm5 | None = None, entries: int = 1) -> None:
        self.pm = pm or FakePm5()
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
            reply = encode(self.pm.process(decode(report[1:]).contents))
            self.to_read.append(report[:1] + reply.ljust(len(report) - 1, b"\0"))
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
        try:
            reply = bytearray(encode(self.pm.process(decode(frame).contents)))
        except FrameError:
            return  # a damaged frame is dropped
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
