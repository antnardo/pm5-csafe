"""The simulated monitor: what it makes of a frame, state by state."""

import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Literal

from pm5_csafe.commands import SHORT, WRAPPERS, Cmd, Pm, Units, Wrapper, split
from pm5_csafe.fake.session import Phase, Session, power
from pm5_csafe.frame import DEFAULT_ADDRESS
from pm5_csafe.readings import BLOCK, IntervalType
from pm5_csafe.reply import Previous, State
from pm5_csafe.workouts import SCREEN_TYPE_WORKOUT, DisplayUnits, Goal, Screen, WorkoutType

DURATION_ERROR = 64
WORKOUT_NUMBER_ERROR = 381
SPLIT_ERROR = 65
LICENCE_ERROR = 128

MAX_SPLITS = 100
"""100 splits of 100 m were accepted by both our monitors [real], though the document says
50 [p. 51]. More is refused [assumed]."""

# [p. 50-51]
_LIMITS = {Goal.TIME: (20, 35999), Goal.DISTANCE: (100, 50_000), Goal.CALORIES: (5, 65535)}
_SPLIT_LIMITS = {Goal.TIME: (20, 5400), Goal.DISTANCE: (100, 60_000), Goal.CALORIES: (5, 65535)}

_TYPES = {
    Goal.TIME: WorkoutType.TIME,
    Goal.DISTANCE: WorkoutType.DISTANCE,
    Goal.CALORIES: WorkoutType.CALORIES,
}
_NEXT_STATE = {
    Cmd.RESET: State.READY,
    Cmd.GO_READY: State.READY,
    Cmd.GO_IDLE: State.IDLE,
    Cmd.GO_HAVE_ID: State.HAVE_ID,
    Cmd.GO_IN_USE: State.IN_USE,
    Cmd.GO_FINISHED: State.FINISHED,
}
_SCREENS = frozenset(range(13)) | {int(u) for u in DisplayUnits}  # [p. 107-108]
_TERMINATE = bytes((SCREEN_TYPE_WORKOUT, Screen.TERMINATE))
_STROKES_PER_MINUTE = 0x54  # [real]
_PROGRAMMING = frozenset({Pm.SET_WORKOUT_TYPE, Pm.SET_WORKOUT_DURATION, Pm.CONFIGURE_WORKOUT})

Order = Literal["little", "big"]


def _commands(contents: bytes) -> list[tuple[int, bytes]] | None:
    """The commands of a frame, or None if one is cut short, in a wrapper or not [p. 10]."""
    try:
        commands = list(split(contents))
        for code, data in commands:
            if code in WRAPPERS:
                list(split(data))
    except ValueError:
        return None
    return commands


def _block(samples: list[int], size: int, order: Order) -> bytes:
    """Up to ``size`` bytes of 16-bit numbers, taken out of ``samples``. Always 33 bytes, the
    first telling how many count [p. 56]."""
    count = min(size, BLOCK) // 2
    taken, samples[:] = samples[:count], samples[count:]
    data = b"".join(value.to_bytes(2, order) for value in taken)
    return bytes((len(data),)) + data.ljust(BLOCK, b"\0")


class Refusal(Exception):  # noqa: N818 - a normal answer of the monitor, not a fault
    """Raise it to refuse a frame. ``error`` goes to the error register."""

    def __init__(self, error: int = 0, previous: Previous = Previous.REJECTED) -> None:
        super().__init__(previous, error)
        self.previous = previous
        self.error = error


@dataclass(frozen=True)
class Quirks:
    """What some monitors do, some days. By default, none of it."""

    rowing_already: bool = False
    """Someone was rowing before your program came: OFFLINE, every order refused [real]."""
    remembered_split: int = 0
    """Metres of the split left by the workout before: a shorter goal is refused [real]."""
    keeps_old_count: bool = False
    """The first goal after rowing starts with the old count, the second is right [real].
    The rest is [assumed]: rowing adds to that count, and a goal it already exceeds ends at
    the first stroke."""
    late_start: bool = False
    """GO_IN_USE is ignored at the end of a frame that also sets the goal. Seen by another
    public project, never by us [assumed]."""
    refuses_proprietary_workouts: bool = False
    """Workouts of the proprietary route need a licence: error 128, on our monitors over USB [real]."""
    ignores_public_calories: bool = False
    """A public calorie goal is accepted, and the workout before stays: firmware 39 [real]."""
    strict_screen: bool = False
    """Unknown display units are refused. Our monitors accept them [real]."""


class FakePm5:
    """The monitor. ``start_rowing``, ``wait`` and ``press_menu`` are the hands of the rower,
    ``process`` is the cable.

    ``refuse``: public commands to refuse, to test how a program takes it. ``error``: the
    error register, as if something had gone wrong before.
    """

    def __init__(
        self,
        serial: str = "430000000",
        *,
        quirks: Quirks | None = None,
        clock: Callable[[], float] | None = None,
        refuse: Iterable[int] = (),
        error: int = 0,
        firmware: int = 300,
        session: Session | None = None,
    ) -> None:
        self.serial = serial
        self.quirks = quirks or Quirks()
        self.firmware = firmware
        self.refuse = set(refuse)
        self.error = error
        self.toggle = False
        self.heart_rate = 0
        self.drag_factor = 120
        self.interval_type = int(IntervalType.NONE)
        """Of the last interval programmed."""
        self.battery_percent = 100
        self.machine_type = 5
        self.force: list[int] = []
        """Points of the force curve still to be read. Fill it: rowing does not."""
        self.heartbeats: list[int] = []
        self.split: tuple[Goal, int] | None = None
        self.stored: dict[int, tuple[Goal, int]] = {n: (Goal.DISTANCE, 1000 * n) for n in range(1, 11)}
        """What SET_PROGRAM 1 to 10 loads [real]. These distances are invented."""
        self.screen: int | None = None
        self.shown_error = 0
        """The number on the screen after a damaged frame."""
        self.frames = 0
        """Frames processed."""
        self.workout_type = int(WorkoutType.JUST_ROW)
        self.address = DEFAULT_ADDRESS
        """The one it answers to in extended frames."""
        self.accepts_standard_frames = True

        self.session = session or Session()
        self._clock = clock
        self._skipped = 0.0
        self._wanted: tuple[Goal, int] | None = None
        self._last_kind: Goal | None = None
        self._old_count_shown = False
        # A link may ask from another thread than the test.
        self._lock = threading.RLock()
        if self.quirks.remembered_split:
            self.split = Goal.DISTANCE, self.quirks.remembered_split
        if self.quirks.rowing_already:
            self.session.state = State.OFFLINE

    # ── the rower ─────────────────────────────────────────────────────────

    @property
    def now(self) -> float:
        """The time of the monitor, in seconds."""
        return self._skipped + (self._clock() if self._clock else 0.0)

    def wait(self, seconds: float) -> None:
        """Let time go by, at once."""
        with self._lock:
            self._skipped += seconds
            self._update()

    def start_rowing(self, speed: float = 4.0, stroke_rate: int = 24, at: float | None = None) -> None:
        """Someone rows, in metres per second, now or from the instant ``at``.

        A programmed workout starts with the first stroke, not with GO_IN_USE [real].
        Without one, the monitor opens a free session and turns OFFLINE [real]."""
        with self._lock:
            now = self.now
            if at is None or at > now:
                self._update()
            self.session.rower.change(now if at is None else at, speed, stroke_rate)

    def stop_rowing(self, at: float | None = None) -> None:
        self.start_rowing(0.0, 0, at)

    def row(self, seconds: float, metres: float) -> None:
        """Someone rows that far in that time, then stops. It takes no time."""
        if seconds <= 0:
            raise ValueError("rowing takes more than 0 seconds")
        self.start_rowing(metres / seconds)
        self.wait(seconds)
        self.stop_rowing()

    def press_menu(self) -> None:
        """The Menu button: end of the workout, back to READY [p. 50]."""
        with self._lock:
            now = self._update()
            self.session.rower.change(now, 0.0, 0)
            self._forget(now)

    def cut_link(self) -> None:
        """The cable or the radio is lost. During a workout the monitor goes on, but it is
        then OFFLINE [real]."""
        with self._lock:
            now = self._update()
            if self.session.state is State.IN_USE and self.session.phase is Phase.ROWING:
                self.session.enter(State.OFFLINE, now)

    def _update(self) -> float:
        now = self.now
        self.session.advance(now)
        return now

    def _forget(self, now: float) -> None:
        self.session.goal = None
        self.session.ready_to_row = False
        self.session.clear()
        self.session.enter(State.READY, now)

    # ── what a test looks at ──────────────────────────────────────────────

    @property
    def state(self) -> State:
        with self._lock:
            self._update()
            return self.session.state

    @state.setter
    def state(self, state: State) -> None:
        with self._lock:
            self.session.enter(state, self._update())

    @property
    def phase(self) -> Phase:
        with self._lock:
            self._update()
            return self.session.phase

    @property
    def seconds(self) -> float:
        with self._lock:
            self._update()
            return self.session.seconds

    @property
    def metres(self) -> float:
        with self._lock:
            self._update()
            return self.session.metres

    @property
    def calories(self) -> float:
        with self._lock:
            self._update()
            return self.session.calories

    @property
    def watts(self) -> float:
        return power(self._shown()[0])

    @property
    def pace_per_500m(self) -> float:
        """In seconds, 0 before the first stroke."""
        speed = self._shown()[0]
        return 500 / speed if speed else 0.0

    @property
    def strokes_per_minute(self) -> int:
        return self._shown()[1]

    def _shown(self) -> tuple[float, int]:
        with self._lock:
            self._update()
            return self.session.shown

    @property
    def goal(self) -> tuple[Goal, float] | None:
        with self._lock:
            self._update()
            return self.session.goal

    # ── one frame ─────────────────────────────────────────────────────────

    def process(self, contents: bytes) -> bytes:
        """The contents of a frame in, the contents of the reply out."""
        with self._lock:
            now = self._update()
            self.frames += 1
            self._wanted = None
            commands = _commands(contents)
            previous, answer = Previous.BAD if commands is None else Previous.OK, b""
            try:
                for code, data in commands or ():
                    if code in self.refuse:
                        raise Refusal
                    late = code == Cmd.GO_IN_USE and self._wanted is not None
                    if not (late and self.quirks.late_start):
                        answer += self._command(code, data, now)
            except Refusal as refusal:
                # What was answered before the refusal is kept, what follows is not done [real].
                previous = refusal.previous
                self.error = self.error or refusal.error  # the first error stays [real]
            self._update()  # someone rowing already starts the workout at once
            if previous is Previous.OK:  # a refusal leaves bit 7 alone, RESET sets it [real]
                self.toggle = contents == bytes((Cmd.RESET,)) or not self.toggle
            return bytes((self.toggle << 7 | previous | self.session.state,)) + answer

    def _orders_refused(self) -> bool:
        return self.session.state is State.OFFLINE

    def _command(self, code: int, data: bytes, now: float) -> bytes:
        if code == Cmd.GET_STATUS:
            return b""
        if code in _NEXT_STATE:
            self.change_state(Cmd(code), now)
            return b""
        if code in WRAPPERS:
            inner = b"".join(self._wrapped(code, sub, more, now) for sub, more in split(data))
            return bytes((code, len(inner))) + inner
        if code >= SHORT:
            value = self._read(code)
            # An unknown command is skipped, the next ones are processed [p. 10] [real].
            return b"" if value is None else bytes((code, len(value))) + value
        self._write(code, data)
        return b""  # nothing acknowledges a public write [real], unlike the samples of p. 86

    def change_state(self, command: Cmd, now: float) -> None:
        """RESET, GO_IDLE and the like. Raises ``Refusal``."""
        state = self.session.state
        busy = state in (State.IN_USE, State.PAUSED)
        if self._orders_refused():
            raise Refusal  # until Menu, or terminate [real]
        if command is Cmd.GO_FINISHED and not busy:
            raise Refusal  # [real]
        if command is Cmd.GO_IDLE and state is State.IN_USE:
            raise Refusal  # [real]
        if command is Cmd.RESET and busy:
            raise Refusal  # [real]; [assumed] in PAUSED
        if command is Cmd.GO_IN_USE and state is State.IN_USE:
            return
        if command is Cmd.GO_FINISHED:
            self.session.terminate(now)
        if command is Cmd.RESET:  # the split stays [shared]
            self.set_goal(None)
        self.session.enter(_NEXT_STATE[command], now)

    def _read(self, code: int) -> bytes | None:
        """Formats [p. 51-52], units [real]."""

        def number(value: float, *unit: int) -> bytes:
            whole = int(value + 1e-6)  # 499.9999999 m rowed are 500
            return (whole & 0xFFFF).to_bytes(2, "little") + bytes(unit)

        session = self.session
        speed, stroke_rate = session.shown
        minutes, seconds = divmod(int(session.seconds_at_stroke + 1e-6), 60)
        values = {
            Cmd.GET_VERSION: bytes((22, 2, 5, 0, 0)) + number(self.firmware),
            Cmd.GET_SERIAL: self.serial.encode("ascii"),
            Cmd.GET_TIME: bytes((*divmod(minutes, 60), seconds)),
            Cmd.GET_DISTANCE: number(session.metres, Units.METRES),
            Cmd.GET_CALORIES: number(session.calories),
            Cmd.GET_PACE: number(min(0xFFFF, round(1000 / speed)) if speed else 0, Units.SECONDS_PER_KM),
            Cmd.GET_CADENCE: number(stroke_rate, _STROKES_PER_MINUTE),
            Cmd.GET_POWER: number(round(power(speed)), Units.WATTS),
            Cmd.GET_HEART_RATE: bytes((self.heart_rate,)),
        }
        return values.get(Cmd(code)) if code in Cmd else None

    def _write(self, code: int, data: bytes) -> None:
        if self._orders_refused():
            raise Refusal  # [real]
        if code == Cmd.SET_TIME_GOAL and len(data) == 3:
            self._wanted = Goal.TIME, data[0] * 3600 + data[1] * 60 + data[2]
        elif code == Cmd.SET_DISTANCE_GOAL and len(data) == 3:
            unit = {int(Units.METRES): 1, int(Units.KILOMETRES): 1000}.get(data[2])
            if unit is None:
                raise Refusal(previous=Previous.BAD)  # [assumed]
            self._wanted = Goal.DISTANCE, int.from_bytes(data[:2], "little") * unit
        elif code == Cmd.SET_CALORIE_GOAL and len(data) == 2:
            self._wanted = Goal.CALORIES, int.from_bytes(data, "little")
        elif code in (Cmd.SET_TIME_GOAL, Cmd.SET_DISTANCE_GOAL, Cmd.SET_CALORIE_GOAL):
            raise Refusal(previous=Previous.BAD)  # [assumed]
        elif code == Cmd.SET_PROGRAM and data and data[0]:
            if data[0] not in self.stored:
                raise Refusal(WORKOUT_NUMBER_ERROR)  # [real]
            self.workout_type = _TYPES[self.stored[data[0]][0]]
            self.set_goal(self.stored[data[0]])
        elif code == Cmd.SET_PROGRAM and self._wanted is not None:
            self.check_goal(*self._wanted, _LIMITS[self._wanted[0]])
            if self._wanted[0] is Goal.CALORIES and self.quirks.ignores_public_calories:
                return
            self.workout_type = _TYPES[self._wanted[0]]
            self.set_goal(self._wanted)

    def check_goal(self, goal: Goal, amount: float, limits: tuple[int, int]) -> None:
        """SET_PROGRAM checks everything, and a wrong value aborts the whole frame [p. 50]."""
        if not limits[0] <= amount <= limits[1]:
            raise Refusal(DURATION_ERROR)
        if self.split is None:
            return
        kind, split = self.split
        low, high = _SPLIT_LIMITS[goal]
        # 2 minutes and 300 calories were refused after a split of 500 m [real]. That any other
        # kind of goal is, however long, is [assumed].
        if kind is not goal or not low <= split <= high or not split <= amount <= split * MAX_SPLITS:
            raise Refusal(SPLIT_ERROR)

    def set_goal(self, goal: tuple[Goal, float] | None) -> None:
        """Take a goal already checked, or None to remove it. The counters start again."""
        session = self.session
        session.goal = goal
        session.ready_to_row = False
        if goal is not None:
            self._last_kind = goal[0]
        if self.quirks.keeps_old_count and session.seconds and not self._old_count_shown:
            self._old_count_shown = goal is not None  # RESET does not use it up
            session.rearm()
        else:
            self._old_count_shown = False
            session.clear()

    # ── inside a wrapper ──────────────────────────────────────────────────

    def _wrapped(self, wrapper: int, code: int, data: bytes, now: float) -> bytes:
        public = wrapper == Wrapper.PUBLIC
        order: Order = "little" if public else "big"
        if code >= SHORT:
            value = self._wrapped_read(code, order)
            if value is None and not public:
                value = self.proprietary_read(code, now)
            if value is None:
                return b""  # skipped, like any unknown command [assumed]
            return bytes((code, len(value))) + value if value else bytes((code,))
        block = None
        if code == Pm.GET_FORCE_PLOT and data:
            block = _block(self.force, data[0], order)
        elif code == Pm.GET_HEARTBEATS and data and not public:
            block = _block(self.heartbeats, data[0], "little")  # as printed [p. 58, 74]
        if block is not None:
            return bytes((code, len(block))) + block
        if code == Pm.SET_SPLIT_DURATION and len(data) == 5:
            self._set_split(data, order)
        elif not public:
            answer = self.proprietary_write(code, data, now)
            if answer is None:
                return b""
            if answer:
                return bytes((code, len(answer))) + answer
        # Nothing but the empty wrapper acknowledges a public write: 1A 00 [real].
        return b"" if public else bytes((code,))

    def _set_split(self, data: bytes, order: Order) -> None:
        if self._orders_refused():
            raise Refusal  # [assumed], from the public orders
        if data[0] not in Goal:
            raise Refusal(previous=Previous.BAD)  # [assumed]
        kind = Goal(data[0])
        amount = int.from_bytes(data[1:], order) // (100 if kind is Goal.TIME else 1)
        # It is judged against the goal of its own frame, or else the last one, RESET or
        # not: of another kind, it is acknowledged and not taken [real].
        judge = self._wanted[0] if self._wanted else self._last_kind
        if order == "little" and judge not in (None, kind):
            return
        self.split = kind, amount

    def proprietary_read(self, code: int, now: float) -> bytes | None:
        """Data of a short proprietary command, empty for a bare acknowledgement, None if
        unknown. Extend it in a subclass."""
        known = {Pm.GET_BATTERY: self.battery_percent, Pm.GET_MACHINE_TYPE: self.machine_type}
        return bytes((known[Pm(code)],)) if code in known else None

    def proprietary_write(self, code: int, data: bytes, now: float) -> bytes | None:
        """The same for a long command. Raise ``Refusal`` to refuse the frame."""
        if self._orders_refused() and (code, data) != (Pm.SET_SCREEN_STATE, _TERMINATE):
            raise Refusal  # terminate passes [real], the others are [assumed]
        if code in _PROGRAMMING and self.quirks.refuses_proprietary_workouts:
            raise Refusal(LICENCE_ERROR)
        if code == Pm.SET_WORKOUT_DURATION and len(data) == 5 and data[0] in Goal:
            goal = Goal(data[0])
            self.set_goal((goal, int.from_bytes(data[1:], "big") / (100 if goal is Goal.TIME else 1)))
        elif code == Pm.SET_WORKOUT_TYPE and data:
            self.workout_type = data[0]
        elif code == Pm.SET_INTERVAL_TYPE and data:
            self.interval_type = data[0]
        elif code == Pm.SET_SCREEN_STATE:
            if len(data) != 2:
                raise Refusal(previous=Previous.BAD)  # [assumed]
            self.set_screen(data[0], data[1], now)
        return b""

    def set_screen(self, kind: int, value: int, now: float) -> None:
        """SET_SCREEN_STATE: display units, prepare to row, terminate."""
        if kind != SCREEN_TYPE_WORKOUT:
            return
        if self.quirks.strict_screen and value not in _SCREENS:
            raise Refusal(previous=Previous.BAD)
        self.screen = value
        session = self.session
        if value == Screen.PREPARE_TO_ROW:
            if session.state is State.FINISHED:
                session.enter(State.READY, now)  # one workout after another [assumed]
            session.ready_to_row = True
        elif value == Screen.TERMINATE:
            if session.phase is Phase.ROWING and session.state is not State.OFFLINE:
                session.terminate(now)
                session.goal = None
                session.enter(State.FINISHED, now)  # [assumed]
            else:  # out of OFFLINE: at once here, 0.2 to 2 s later on a real one [real]
                self._forget(now)

    def _wrapped_read(self, code: int, order: Order) -> bytes | None:
        session = self.session
        if code in (Pm.GET_WORK_TIME, Pm.GET_WORK_DISTANCE):
            # What is left on a goal of this kind [real]. The public wrapper moves by whole
            # seconds or metres, and a fifth byte holds the rest [real].
            if code == Pm.GET_WORK_TIME:
                value, unit = session.remaining(Goal.TIME, session.seconds), 100
            else:
                value, unit = session.remaining(Goal.DISTANCE, session.metres), 10
            fine = round(value * unit)
            if order == "big":
                return fine.to_bytes(4, order)  # [p. 68-70]
            return (fine - fine % unit).to_bytes(4, order) + bytes((fine % unit,))
        if code == Pm.GET_ERROR_VALUE:
            return self.error.to_bytes(2, order)  # reading does not clear it [real]
        if code == Pm.GET_DRAG_FACTOR:
            return bytes((self.drag_factor,))
        if code == Pm.GET_WORKOUT_TYPE:
            # A workout rowed OFFLINE, for want of GO_IN_USE, keeps its type [real].
            free = session.state is State.OFFLINE and session.goal is None
            return bytes((WorkoutType.JUST_ROW if free else self.workout_type,))
        if code == Pm.GET_WORKOUT_STATE:
            return bytes((session.phase,))
        if code == Pm.GET_INTERVAL_TYPE:
            return bytes((self.interval_type,))
        if code == Pm.GET_INTERVAL_COUNT:
            return b"\x00"  # intervals are not played
        if code == Pm.GET_REST_TIME:
            return bytes(2)
        if code == Pm.GET_SCREEN_STATUS:
            return b"\x00"  # nothing pending
        return None
