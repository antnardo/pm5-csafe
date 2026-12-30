"""Workouts, as the contents of the frames that program them.

Two routes, never to be mixed in one session:

- the **public** route: goal, split and SET_PROGRAM, then GO_IN_USE in a frame of its
  own. Open on USB and Bluetooth. Distance, time and calories, no intervals;
- the **proprietary** route: a workout type, its durations, then a screen command.
  Every kind of workout. Open on Bluetooth; restricted on USB.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum

from pm5_csafe.commands import Cmd, Pm, Units, Wrapper, long, pack, wrap
from pm5_csafe.commands import split as split_commands


class Goal(IntEnum):
    """What a duration counts. The value is the identifier sent to the PM."""

    TIME = 0x00
    CALORIES = 0x40
    DISTANCE = 0x80
    WATT_MINUTES = 0xC0
    """By the proprietary route only. Page 77 also prints 60 for a duration: the samples of
    pages 90 and 93 use C0, and so do we [assumed]."""


class WorkoutType(IntEnum):
    JUST_ROW_NO_SPLITS = 0
    JUST_ROW = 1
    DISTANCE_NO_SPLITS = 2
    DISTANCE = 3
    TIME_NO_SPLITS = 4
    TIME = 5
    TIME_INTERVAL = 6
    DISTANCE_INTERVAL = 7
    VARIABLE_INTERVAL = 8
    VARIABLE_UNDEFINED_REST = 9
    CALORIES = 10
    WATT_MINUTES = 11
    CALORIE_INTERVAL = 12
    WATT_MINUTE_INTERVAL = 13


class Screen(IntEnum):
    """Workout screens that act as commands."""

    PREPARE_TO_ROW = 1
    TERMINATE = 2


class DisplayUnits(IntEnum):
    """What the PM shows in large digits."""

    TIME_METRES = 30
    PACE = 31
    WATTS = 32
    CALORIES_PER_HOUR = 33
    CALORIES = 46


SCREEN_TYPE_WORKOUT = 1
MAX_SPLITS = 50
MAX_REST = 595
PUBLIC_DISTANCE = 50_000
"""Metres: the longest distance goal of the public route [p. 50]."""

FIXED_TYPES = {
    Goal.TIME: WorkoutType.TIME,
    Goal.CALORIES: WorkoutType.CALORIES,
    Goal.DISTANCE: WorkoutType.DISTANCE,
    Goal.WATT_MINUTES: WorkoutType.WATT_MINUTES,
}
INTERVAL_TYPES = {
    Goal.TIME: WorkoutType.TIME_INTERVAL,
    Goal.CALORIES: WorkoutType.CALORIE_INTERVAL,
    Goal.DISTANCE: WorkoutType.DISTANCE_INTERVAL,
    Goal.WATT_MINUTES: WorkoutType.WATT_MINUTE_INTERVAL,
}
_INTERVAL_TYPE = {Goal.TIME: 0, Goal.DISTANCE: 1, Goal.CALORIES: 6, Goal.WATT_MINUTES: 8}
_FREE_REST_TYPE = {Goal.TIME: 3, Goal.DISTANCE: 4, Goal.CALORIES: 7, Goal.WATT_MINUTES: 9}
# The document gives no limits for watt-minutes: these are [assumed].
_WATT_MINUTES = {Goal.WATT_MINUTES: (1, 65535)}
_FIXED_LIMITS = {
    Goal.TIME: (20, 35999),
    Goal.CALORIES: (5, 65535),
    Goal.DISTANCE: (100, 999_999),
} | _WATT_MINUTES
_INTERVAL_LIMITS = {
    Goal.TIME: (20, 3599),
    Goal.CALORIES: (5, 999),
    Goal.DISTANCE: (100, 999_999),
} | _WATT_MINUTES
_SPLIT_LIMITS = {
    Goal.TIME: (20, 5400),
    Goal.CALORIES: (5, 65535),
    Goal.DISTANCE: (100, 60_000),
} | _WATT_MINUTES
_USUAL_SPLIT = {Goal.TIME: 300, Goal.CALORIES: 20, Goal.DISTANCE: 500, Goal.WATT_MINUTES: 200}


@dataclass(frozen=True)
class Pace:
    """A target: seconds per 500 m, to the hundredth. 125.0 is 2:05."""

    seconds: float

    def command(self) -> bytes:
        return _target(Pm.SET_TARGET_PACE, round(self.seconds * 100), 4)


@dataclass(frozen=True)
class Watts:
    """A target: average watts [assumed]."""

    watts: int

    def command(self) -> bytes:
        return _target(Pm.SET_TARGET_WATTS, self.watts, 2)


@dataclass(frozen=True)
class CaloriesPerHour:
    """A target: calories per hour [assumed]."""

    calories: int

    def command(self) -> bytes:
        return _target(Pm.SET_TARGET_CALORIES_PER_HOUR, self.calories, 2)


type Target = Pace | Watts | CaloriesPerHour


def _target(code: Pm, value: int, size: int) -> bytes:
    if not 0 < value < 1 << 8 * size:
        raise ValueError(f"the target must be above 0 and fit in {size} bytes")
    return long(code, value.to_bytes(size, "big"))


@dataclass(frozen=True)
class Interval:
    """One interval: seconds, metres, calories or watt-minutes, then seconds of rest.

    ``rest=None``: rest as long as you like, the next interval starts when you row."""

    goal: Goal
    amount: int
    rest: int | None = 0
    target: Target | None = None

    def __post_init__(self) -> None:
        _check(self.goal, self.amount, _INTERVAL_LIMITS)
        if self.target is not None:
            self.target.command()  # raises ValueError
        if self.rest is not None and not 0 <= self.rest <= MAX_REST:
            raise ValueError(f"the rest must be 0 to {MAX_REST} seconds")


def _check(goal: Goal, amount: int, limits: dict[Goal, tuple[int, int]], what: str = "") -> None:
    low, high = limits[goal]
    if not low <= amount <= high:
        raise ValueError(f"{goal.name.lower().replace('_', '-')} {what}must be {low} to {high}, not {amount}")


def default_split(goal: Goal, amount: int) -> int:
    """A split the PM accepts: not longer than the goal, not more than 50 of them."""
    return max(min(amount, _USUAL_SPLIT[goal]), -(-amount // MAX_SPLITS))


def _checked_split(goal: Goal, amount: int, split: int | None) -> int:
    if split is None:
        return default_split(goal, amount)
    _check(goal, split, _SPLIT_LIMITS, "split ")
    if split > amount or amount > split * MAX_SPLITS:
        raise ValueError(f"the split must not exceed the goal nor make more than {MAX_SPLITS} splits")
    return split


def _raw(goal: Goal, amount: int) -> int:
    return amount * 100 if goal is Goal.TIME else amount  # time travels in 0.01 s


def _duration(code: Pm, goal: Goal, amount: int) -> bytes:
    return long(code, bytes((goal,)) + _raw(goal, amount).to_bytes(4, "big"))


# ── public route ──────────────────────────────────────────────────────────────


def public(goal: Goal, amount: int, split: int | None = None) -> bytes:
    """Goal, split and SET_PROGRAM in one frame. Follow it with GO_IN_USE."""
    if goal is Goal.WATT_MINUTES:
        raise ValueError("the public route has no watt-minutes")
    limits = _FIXED_LIMITS | {Goal.DISTANCE: (100, PUBLIC_DISTANCE)}
    _check(goal, amount, limits)
    if goal is Goal.CALORIES:
        # The public split has no calorie form, so none is sent. Firmware 39 accepts the goal
        # and keeps the workout before [real]: read back what it took.
        if split is not None:
            raise ValueError("the public route has no calorie split")
        return long(Cmd.SET_CALORIE_GOAL, amount.to_bytes(2, "little")) + long(Cmd.SET_PROGRAM, bytes(2))
    if goal is Goal.TIME:
        minutes, seconds = divmod(amount, 60)
        head = long(Cmd.SET_TIME_GOAL, bytes((*divmod(minutes, 60), seconds)))
    else:
        head = long(Cmd.SET_DISTANCE_GOAL, amount.to_bytes(2, "little") + bytes((Units.METRES,)))
    size = _raw(goal, _checked_split(goal, amount, split))
    middle = wrap(
        Wrapper.PUBLIC,
        long(Pm.SET_SPLIT_DURATION, bytes((goal,)) + size.to_bytes(4, "little")),
    )
    return head + middle + long(Cmd.SET_PROGRAM, bytes(2))


def public_goal(contents: bytes) -> tuple[Goal, int] | None:
    """The goal in contents made by ``public``, None when they carry none."""
    for code, data in split_commands(contents):
        if code == Cmd.SET_TIME_GOAL and len(data) == 3:
            return Goal.TIME, data[0] * 3600 + data[1] * 60 + data[2]
        if code == Cmd.SET_DISTANCE_GOAL and len(data) == 3 and data[2] == Units.METRES:
            return Goal.DISTANCE, int.from_bytes(data[:2], "little")
        if code == Cmd.SET_CALORIE_GOAL and len(data) == 2:
            return Goal.CALORIES, int.from_bytes(data, "little")
    return None


# ── proprietary route ─────────────────────────────────────────────────────────


def _screen(value: int) -> bytes:
    return long(Pm.SET_SCREEN_STATE, bytes((SCREEN_TYPE_WORKOUT, value)))


def _start() -> list[bytes]:
    return [long(Pm.CONFIGURE_WORKOUT, b"\x01"), _screen(Screen.PREPARE_TO_ROW)]


def just_row() -> list[bytes]:
    """Free rowing."""
    commands = [long(Pm.SET_WORKOUT_TYPE, bytes((WorkoutType.JUST_ROW,))), _screen(Screen.PREPARE_TO_ROW)]
    return pack(commands, Wrapper.SET_CONFIG)


def fixed(goal: Goal, amount: int, split: int | None = None, target: Target | None = None) -> list[bytes]:
    """A distance, a time, calories or watt-minutes, with splits.

    The document shows a target inside intervals only: its place here is [assumed]."""
    _check(goal, amount, _FIXED_LIMITS)
    commands = [
        long(Pm.SET_WORKOUT_TYPE, bytes((FIXED_TYPES[goal],))),
        _duration(Pm.SET_WORKOUT_DURATION, goal, amount),
        _duration(Pm.SET_SPLIT_DURATION, goal, _checked_split(goal, amount, split)),
        *([] if target is None else [target.command()]),
        *_start(),
    ]
    return pack(commands, Wrapper.SET_CONFIG)


def intervals(interval: Interval) -> list[bytes]:
    """The same interval, repeated until the rower stops."""
    if interval.rest is None:  # [p. 98]
        raise ValueError("a free rest goes with variable intervals: repeat this one there, 50 times at most")
    commands = [
        long(Pm.SET_WORKOUT_TYPE, bytes((INTERVAL_TYPES[interval.goal],))),
        _duration(Pm.SET_WORKOUT_DURATION, interval.goal, interval.amount),
        long(Pm.SET_REST_DURATION, interval.rest.to_bytes(2, "big")),
        *([] if interval.target is None else [interval.target.command()]),
        *_start(),
    ]
    return pack(commands, Wrapper.SET_CONFIG)


def variable_intervals(sequence: Sequence[Interval]) -> list[bytes]:
    """Different intervals, one after the other. Long ones take several frames."""
    if not 1 <= len(sequence) <= MAX_SPLITS:
        raise ValueError(f"1 to {MAX_SPLITS} intervals")
    commands: list[bytes] = []
    free_rest = any(interval.rest is None for interval in sequence)
    for number, interval in enumerate(sequence):
        commands.append(long(Pm.SET_INTERVAL_COUNT, bytes((number,))))
        if number == 0:
            commands.append(long(Pm.SET_WORKOUT_TYPE, bytes((WorkoutType.VARIABLE_INTERVAL,))))
        types = _FREE_REST_TYPE if interval.rest is None else _INTERVAL_TYPE
        commands += [
            long(Pm.SET_INTERVAL_TYPE, bytes((types[interval.goal],))),
            _duration(Pm.SET_WORKOUT_DURATION, interval.goal, interval.amount),
            long(Pm.SET_REST_DURATION, (interval.rest or 0).to_bytes(2, "big")),
            *([] if interval.target is None else [interval.target.command()]),
            long(Pm.CONFIGURE_WORKOUT, b"\x01"),
        ]
    if free_rest:  # [p. 96]: the split of 0 m keeps the penalties of a biathlon away
        commands.append(long(Pm.SET_WORKOUT_TYPE, bytes((WorkoutType.VARIABLE_UNDEFINED_REST,))))
        commands.append(_duration(Pm.SET_SPLIT_DURATION, Goal.DISTANCE, 0))
    commands.append(_screen(Screen.PREPARE_TO_ROW))
    return pack(commands, Wrapper.SET_CONFIG)


def terminate() -> bytes:
    """End the workout in progress."""
    return wrap(Wrapper.SET_CONFIG, _screen(Screen.TERMINATE))


def display_units(units: DisplayUnits) -> bytes:
    """Change what the PM shows, without touching the workout."""
    return wrap(Wrapper.SET_CONFIG, _screen(units))
