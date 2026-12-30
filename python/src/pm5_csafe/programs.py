"""Workouts as objects, and the way each one reaches the monitor.

You say what you want, ``route`` picks the frames: the public route when it can do it, the
proprietary one otherwise. The objects are the same over USB and Bluetooth.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from pm5_csafe import workouts
from pm5_csafe.commands import Cmd, long
from pm5_csafe.workouts import Goal, Interval, WorkoutType

LAST_STORED = 10


@dataclass(frozen=True)
class Fixed:
    """A distance, a time or a number of calories. Seconds, metres or calories."""

    goal: Goal
    amount: int
    split: int | None = None

    def __post_init__(self) -> None:
        workouts.fixed(self.goal, self.amount, self.split)  # raises ValueError


@dataclass(frozen=True)
class JustRow:
    """Free rowing."""


@dataclass(frozen=True)
class Intervals:
    """The same interval, repeated until the rower stops."""

    interval: Interval


@dataclass(frozen=True)
class Variable:
    """Different intervals, one after the other. Also for a known number of equal ones."""

    sequence: Sequence[Interval]

    def __post_init__(self) -> None:
        object.__setattr__(self, "sequence", tuple(self.sequence))
        workouts.variable_intervals(self.sequence)  # raises ValueError


@dataclass(frozen=True)
class Stored:
    """A workout stored in the monitor, 1 to 10 [real]. What a slot holds is set on it."""

    number: int

    def __post_init__(self) -> None:
        if not 1 <= self.number <= LAST_STORED:
            raise ValueError(f"the stored workouts go from 1 to {LAST_STORED}, not {self.number}")


type Workout = Fixed | JustRow | Intervals | Variable | Stored


@dataclass(frozen=True)
class Route:
    """The frames of a workout, and what the monitor must then show."""

    frames: tuple[bytes, ...]
    public: bool
    workout_type: WorkoutType | None
    """None: only the monitor knows what it stores."""
    goal: tuple[Goal, int] | None = None
    """The amount the monitor gives back before the first stroke, when it does."""


def route(workout: Workout) -> Route:
    """The public route whenever it can: it is open on both links."""
    match workout:
        case Fixed(goal, amount, split):
            kind = workouts.FIXED_TYPES[goal]
            # Firmware 39 accepts public calories and does nothing of them [real].
            if goal is Goal.TIME or (goal is Goal.DISTANCE and amount <= workouts.PUBLIC_DISTANCE):
                return Route((workouts.public(goal, amount, split),), True, kind, (goal, amount))
            return Route(tuple(workouts.fixed(goal, amount, split)), False, kind, (goal, amount))
        case JustRow():
            return Route(tuple(workouts.just_row()), False, WorkoutType.JUST_ROW)
        case Intervals(interval):
            kind = workouts.INTERVAL_TYPES[interval.goal]
            return Route(tuple(workouts.intervals(interval)), False, kind)
        case Variable(sequence):
            frames = tuple(workouts.variable_intervals(sequence))
            return Route(frames, False, WorkoutType.VARIABLE_INTERVAL)
        case Stored(number):
            return Route((stored(number),), True, None)


def stored(number: int) -> bytes:
    """SET_PROGRAM with the number of a stored workout. Follow it with GO_IN_USE."""
    return long(Cmd.SET_PROGRAM, number.to_bytes(2, "little"))
