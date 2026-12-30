"""A rower, and what the monitor counts while time goes by.

Nothing waits here: ``Session.advance(t)`` works out all that happened up to ``t``, each
event at its own instant, however long the jump.

Simplifications, not measurements: the flywheel stops dead, and the speed is constant
between two changes.
"""

from dataclasses import dataclass, field
from enum import IntEnum
from math import inf, nextafter

from pm5_csafe.reply import State
from pm5_csafe.workouts import Goal

# Delays of the monitor [p. 48].
ID_TIMEOUT = 10.0
IDLE_TIMEOUT = 6.0
PAUSE_TIMEOUT = 220.0
FINISH_TIMEOUT = 220.0

LOGGING = 1.0
"""Seconds from the end of a workout to its record. The order is [p. 173] and [real], the
duration is [assumed]."""


class Phase(IntEnum):
    """What GET_WORKOUT_STATE returns, without the states of intervals."""

    WAITING = 0
    ROWING = 1
    ENDED = 10
    TERMINATED = 11
    LOGGED = 12


def power(speed: float) -> float:
    """Watts at a speed in metres per second [p. 117]."""
    return 2.8 * speed**3


def calories_per_hour(watts: float) -> float:
    return watts * 4 * 0.8604 + 300  # [p. 117]


@dataclass
class Rower:
    """Speeds and stroke rates, each from a given instant on."""

    changes: list[tuple[float, float, int]] = field(default_factory=list)

    def change(self, instant: float, speed: float, stroke_rate: int) -> None:
        """From ``instant`` on. What was planned after it is forgotten."""
        self.changes = [c for c in self.changes if c[0] < instant]
        self.changes.append((instant, speed, stroke_rate))

    def pace(self, instant: float) -> tuple[float, int]:
        current = (0.0, 0)
        for start, speed, stroke_rate in self.changes:
            if start <= instant:
                current = (speed, stroke_rate)
        return current

    def next_change(self, instant: float) -> float:
        return min((start for start, _, _ in self.changes if start > instant), default=inf)


@dataclass
class Session:
    """The state of the monitor, the goal, and what has been rowed."""

    rower: Rower = field(default_factory=Rower)
    state: State = State.READY
    phase: Phase = Phase.WAITING
    goal: tuple[Goal, float] | None = None
    ready_to_row: bool = False
    """READY, but with a workout on the screen: rowing starts it, and the
    state becomes OFFLINE [real]."""

    seconds: float = 0.0
    metres: float = 0.0
    calories: float = 0.0
    watt_minutes: float = 0.0
    seconds_at_stroke: float = 0.0
    """The ordinary time stops with the rower, the fine one goes on [real]."""
    shown: tuple[float, int] = (0.0, 0)
    """Speed and stroke rate on the screen. They stay there when rowing stops [real]."""

    first_stroke: float | None = None
    end: float | None = None

    state_follows: bool = True
    """False: rowing and delays leave ``state`` alone. For a program that drives the
    monitor by other means: see "Extending it" in the guide."""

    _now: float | None = None
    _since: float = 0.0
    _last_stroke: float = -inf

    # ── what the program or the rower causes ──────────────────────────────

    def enter(self, state: State, instant: float) -> None:
        self.state, self._since = state, instant
        if state is not State.READY:  # begun, or given up
            self.ready_to_row = False

    def rearm(self) -> None:
        """Wait for a first stroke again. The goal and the counters stay."""
        self.first_stroke = self.end = None
        self.phase = Phase.WAITING
        self._last_stroke = -inf

    def clear(self) -> None:
        """Counters as before any workout. The goal stays."""
        self.seconds = self.metres = self.calories = self.watt_minutes = self.seconds_at_stroke = 0.0
        self.shown = (0.0, 0)
        self.rearm()

    def terminate(self, instant: float) -> None:
        self.phase, self.end = Phase.TERMINATED, instant

    def remaining(self, goal: Goal, done: float) -> float:
        """What is left on a goal of this kind, or what was done without one."""
        if self.goal is None or self.goal[0] is not goal:
            return done
        return max(0.0, self.goal[1] - done)

    # ── time goes by ──────────────────────────────────────────────────────

    def advance(self, until: float) -> None:
        now = self._now
        if now is None:
            now = min([until, *(start for start, _, _ in self.rower.changes)])
        while now < until:
            self._begin(now)
            following = self.next_event(now, until)
            self._count(now, following)
            now = following
            self._conclude(now)
        self._begin(now)
        self._now = now

    def counts(self, now: float) -> bool:
        """Does a stroke given now open the workout? Extend it in a subclass."""
        return not self.state_follows or self.state in (
            State.IN_USE,
            State.PAUSED,
            State.MANUAL,
            State.OFFLINE,
        )

    def _begin(self, now: float) -> None:
        """Someone rowing at this instant opens the workout."""
        speed, stroke_rate = self.rower.pace(now)
        if speed <= 0:
            return
        if self.state_follows:
            if self.state is State.READY and self.ready_to_row:
                # A proprietary workout without GO_IN_USE is counted, but OFFLINE [real].
                self.enter(State.OFFLINE, now)
            elif self.state is State.READY:  # nobody asked for it [p. 49] [real]
                self.clear()
                self.goal = None
                self.enter(State.OFFLINE, now)
            elif self.state is State.IDLE:
                self.enter(State.MANUAL, now)  # [p. 49]
            elif self.state is State.PAUSED:
                self.enter(State.IN_USE, now)  # [p. 49] [real]
        if self.phase is Phase.WAITING and self.counts(now):
            self.phase, self.first_stroke = Phase.ROWING, now
        if self.phase is Phase.ROWING:
            self._last_stroke = now
            self.shown = speed, stroke_rate

    def next_event(self, now: float, until: float) -> float:
        """The next instant when something changes, ``until`` at the latest. A subclass
        whose ``counts`` changes at an instant of its own adds it here."""
        instants = [until, self.rower.next_change(now), self._deadline(now)]
        if self.phase is Phase.ROWING and self.goal is not None:
            goal, amount = self.goal
            rate = self.rates(self.rower.pace(now)[0]).get(goal, 0.0)
            if rate > 0:
                # One step of the clock at least, or a clock too coarse for the last
                # millimetre would stay there for ever.
                goal_reached = now + (amount - self._done(goal)) / rate
                instants.append(max(nextafter(now, inf), goal_reached))
        if self.end is not None and self.phase is not Phase.LOGGED:
            instants.append(self.end + LOGGING)
        return max(now, min(instants))

    def rates(self, speed: float) -> dict[Goal, float]:
        """Per second: seconds, metres, calories and watt-minutes. Extend it in a subclass."""
        if speed <= 0:
            return dict.fromkeys(Goal, 0.0) | {Goal.TIME: 1.0}
        watts = power(speed)
        return {
            Goal.TIME: 1.0,
            Goal.DISTANCE: speed,
            Goal.CALORIES: calories_per_hour(watts) / 3600,
            Goal.WATT_MINUTES: watts / 60,
        }

    def _done(self, goal: Goal) -> float:
        return {
            Goal.TIME: self.seconds,
            Goal.DISTANCE: self.metres,
            Goal.CALORIES: self.calories,
            Goal.WATT_MINUTES: self.watt_minutes,
        }[goal]

    def _count(self, start: float, end: float) -> None:
        if self.phase is not Phase.ROWING:
            return
        speed, _ = self.rower.pace(start)
        rates, duration = self.rates(speed), end - start
        self.seconds += duration * rates[Goal.TIME]
        self.metres += duration * rates[Goal.DISTANCE]
        self.calories += duration * rates[Goal.CALORIES]
        # A subclass written before watt-minutes may not give this rate.
        self.watt_minutes += duration * rates.get(Goal.WATT_MINUTES, 0.0)
        if speed > 0:
            self._last_stroke = end
            self.seconds_at_stroke = self.seconds

    def _deadline(self, now: float) -> float:
        """When the present state ends by itself [p. 48-50]."""
        if not self.state_follows:
            return inf
        if self.state is State.HAVE_ID:
            return self._since + ID_TIMEOUT
        if self.state is State.IN_USE:
            if self.first_stroke is None:
                return self._since + PAUSE_TIMEOUT  # never begun
            if self.rower.pace(now)[0] <= 0:
                return self._last_stroke + IDLE_TIMEOUT
        if self.state is State.PAUSED:
            return self._since + PAUSE_TIMEOUT
        if self.state is State.FINISHED:
            return self._since + FINISH_TIMEOUT
        if self.state is State.MANUAL and self.first_stroke is None:
            return self._since + PAUSE_TIMEOUT
        return inf

    def _conclude(self, now: float) -> None:
        """Goals reached and delays over, at this very instant."""
        if self.phase is Phase.ROWING and self._goal_reached():
            self.phase, self.end = Phase.ENDED, now
            self.seconds_at_stroke = self.seconds
            if self.state_follows and self.state is not State.OFFLINE:  # never says it [real]
                self.enter(State.FINISHED, now)
        elif self.end is not None and now >= self.end + LOGGING:
            self.phase = Phase.LOGGED
        if now < self._deadline(now):
            return
        if self.state is State.IN_USE:
            self.enter(State.PAUSED, now)
        elif self.state is State.PAUSED:
            self.terminate(now)
            self.enter(State.FINISHED, now)
        elif self.state is State.FINISHED:
            self.enter(State.READY, now)
        else:  # HAVE_ID, MANUAL
            self.enter(State.IDLE, now)

    def _goal_reached(self) -> bool:
        """At the end the counter is exactly the goal."""
        if self.goal is None:
            return False
        goal, amount = self.goal
        if self._done(goal) < amount - 1e-6:
            return False
        name = {
            Goal.TIME: "seconds",
            Goal.DISTANCE: "metres",
            Goal.CALORIES: "calories",
            Goal.WATT_MINUTES: "watt_minutes",
        }[goal]
        setattr(self, name, float(amount))
        return True
