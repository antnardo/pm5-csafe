"""The usual tasks, over any link."""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pm5_csafe import programs, readings, workouts
from pm5_csafe.commands import Cmd, Pm
from pm5_csafe.error_codes import ERRORS
from pm5_csafe.link import Link
from pm5_csafe.reply import Reply, State, Status


class Refused(Exception):  # noqa: N818 - a verdict of the PM, not a failure of ours
    """The PM answered no."""

    def __init__(self, status: Status, error: int | None = None, older: bool = False) -> None:
        super().__init__(status, error, older)
        self.status = status
        self.error = error
        self.older = older
        """This error was already there before: the monitor keeps the first one [real], and
        does not say why it refused this time."""

    def __str__(self) -> str:
        state = getattr(self.status.state, "name", self.status.state)
        text = f"{self.status.previous.name} in state {state}"
        if self.status.accepted:
            text = f"accepted, but the monitor stays in state {state}"
        if self.error:
            text += f", error {self.error}: {ERRORS.get(self.error, 'see the official list')}"
            if self.older:
                text += " (an older error, which hides the reason of this refusal)"
        if self.status.state is State.OFFLINE:
            text += ": someone rowed, press Menu on the monitor or call terminate()"
        return text


LICENCE_ERROR = 128


class Locked(Refused):
    """The PM keeps this workout for the programs it has authorised: over USB, everything
    but a distance, a time and the stored workouts [real]."""

    def __str__(self) -> str:
        return (
            "over USB this monitor takes such a workout only from an authorised program "
            f"(error {LICENCE_ERROR}); over Bluetooth it takes it from anyone"
        )


class NotTaken(Exception):  # noqa: N818 - a fact about the PM, not a failure of ours
    """The PM accepted the workout, and shows another one. Being accepted is not being taken."""

    def __init__(self, seconds: float | None, metres: float | None, workout_type: int | None) -> None:
        super().__init__(seconds, metres, workout_type)
        self.seconds = seconds
        self.metres = metres
        self.workout_type = workout_type

    def __str__(self) -> str:
        if self.seconds is None and self.metres is None and self.workout_type is None:
            return "accepted, but the PM does not say what it took"
        kind = self.workout_type
        name = "unknown" if kind is None else workouts.WorkoutType(kind).name if kind in _TYPES else kind
        return f"accepted, but not taken: the PM shows {self.seconds} s, {self.metres} m, workout type {name}"


@dataclass(frozen=True)
class Programmed:
    """A workout the monitor took."""

    status: Status
    public: bool
    """By the public route."""
    exact: bool
    """The monitor gave the amount back. Otherwise it only told the kind of workout, and for
    a stored one, nothing could be compared."""
    workout_type: int | None
    """The kind it shows, a ``workouts.WorkoutType``."""


_TYPES = frozenset(workouts.WorkoutType)
_READINGS, _READING_STEP = 11, 0.2
"""The PM still gives the previous goal for up to a second [real]: look for two."""
_WAITS_OFFLINE = 15
_BLOCKS = 20
"""Of 16 numbers. A force curve has 144 at most [p. 23, Bluetooth document]."""
_AMOUNT_GIVEN_BACK = frozenset({workouts.Goal.TIME, workouts.Goal.DISTANCE})
_Verdict = Callable[[readings.Fine, int | None], bool]


class Monitor:
    """A PM, and what one usually asks of it."""

    def __init__(self, link: Link, sleep: Callable[[float], None] = time.sleep) -> None:
        self._link = link
        self._sleep = sleep

    def send(self, contents: bytes) -> Reply:
        """Send contents, raise ``Refused`` unless the PM accepts them."""
        reply = self._link.exchange(contents)
        if not reply.status.accepted:
            raise Refused(reply.status)
        return reply

    def status(self) -> Status:
        return self._link.exchange(bytes((Cmd.GET_STATUS,))).status

    def identity(self) -> readings.Identity | None:
        return readings.identity(self.send(readings.IDENTITY))

    def measurements(self) -> readings.Measurements:
        return readings.measurements(self.send(readings.MEASUREMENTS))

    def fine(self) -> readings.Fine:
        """Time to the hundredth, distance to the decimetre: see ``readings.Fine``."""
        return readings.fine(self.send(readings.FINE))

    def progress(self) -> readings.Progress:
        """Workout type and state, interval, rest: see ``readings.Progress``."""
        return readings.progress(self.send(readings.PROGRESS))

    def force_curve(self) -> list[int]:
        """The forces of the last drive, in the unit of the PM. Read it once per stroke,
        during the recovery: the monitor gives each number once. [assumed]"""
        return self._samples(readings.FORCE, Pm.GET_FORCE_PLOT)

    def heartbeats(self) -> list[int]:
        """The heartbeat data recorded since the last call, by a proprietary read [assumed]."""
        return self._samples(readings.HEARTBEATS, Pm.GET_HEARTBEATS)

    def _samples(self, contents: bytes, code: Pm) -> list[int]:
        samples: list[int] = []
        for _ in range(_BLOCKS):
            block = readings.samples(self.send(contents), code)
            samples += block
            if len(block) < readings.BLOCK // 2:
                break
        return samples

    def machine(self) -> readings.Machine:
        """Battery and kind of machine, by a proprietary read [assumed]."""
        return readings.machine(self.send(readings.MACHINE))

    def last_error(self) -> int | None:
        """The error register. A PM5 keeps the first error there, and reading it does not
        clear it: after a second refusal, it may tell of an older one."""
        return readings.error_value(self._link.exchange(readings.ERROR_VALUE))

    def reset(self) -> Status:
        """End any workout, then RESET.

        A PM5 refuses RESET during a workout, and GO_FINISHED outside one: the verdict
        of the latter is not looked at.
        """
        self._link.exchange(bytes((Cmd.GO_FINISHED,)))
        return self.send(bytes((Cmd.RESET,))).status

    def clear(self) -> Status:
        """Back to the main menu from anywhere, counters at zero.

        ``reset`` is refused when someone rowed without a program (OFFLINE), and leaves the
        metres of the last row on the counter [real]. This ends the row in progress."""
        if self._link.exchange(bytes((Cmd.GO_FINISHED,))).status.state is State.OFFLINE:
            self.terminate()
            for _ in range(_WAITS_OFFLINE):  # 1 to 2 seconds on a real one [real]
                if self.status().state is not State.OFFLINE:
                    break
                self._sleep(_READING_STEP)
        self._link.exchange(bytes((Cmd.GO_IDLE,)))
        return self.send(bytes((Cmd.RESET,))).status

    def program(self, workout: programs.Workout, *, in_use: bool = False) -> Programmed:
        """Put a workout on the monitor, over USB or Bluetooth, and check that it took it.

        ``programs`` chooses the public or the proprietary route. Whatever was in progress
        ends first. Raises ``Refused``, ``Locked`` when the monitor wants an authorisation,
        ``NotTaken`` when it accepts and shows another workout.

        ``in_use``: also send GO_IN_USE after a proprietary workout. Without it the monitor
        turns OFFLINE at the first stroke and never says FINISHED [real]; that the workout
        survives it is [assumed], and read back. The public route always sends it."""
        route = programs.route(workout)
        try:
            return self._program_once(route, in_use)
        except NotTaken:  # an old count: the same workout sent again is right [real]
            return self._program_once(route, in_use)

    def _program_once(self, route: programs.Route, in_use: bool) -> Programmed:
        self.clear()
        before = self.last_error()
        for contents in route.frames:
            status = self._link.exchange(contents).status
            if not status.accepted:
                error = self.last_error()
                if error == LICENCE_ERROR and not route.public:
                    raise Locked(status, error)
                raise Refused(status, error, older=bool(error) and error == before)
        kind = None if route.public else self._check(route)
        if route.public or in_use:
            status = self._go_in_use()
            if status.state is not State.IN_USE:
                raise Refused(status)
            kind = self._check(route)
        exact = route.goal is not None and route.goal[0] in _AMOUNT_GIVEN_BACK
        return Programmed(status, route.public, exact, kind)

    def _check(self, route: programs.Route) -> int | None:
        if route.goal is not None:
            return self._read_until(_shows(*route.goal))
        if route.workout_type is not None:
            return self._read_until(lambda _, kind: kind == route.workout_type)
        self._sleep(_READINGS * _READING_STEP)  # a stored workout: nothing to compare
        return readings.workout_type(self._link.exchange(readings.TAKEN))

    def _read_until(self, right: _Verdict) -> int | None:
        """The kind of workout shown, once ``right`` agrees. Raises ``NotTaken``."""
        fine, kind = readings.Fine(None, None), None
        for attempt in range(_READINGS):
            if attempt:
                self._sleep(_READING_STEP)
            reply = self._link.exchange(readings.TAKEN)
            fine, kind = readings.fine(reply), readings.workout_type(reply)
            if right(fine, kind):
                return kind
        raise NotTaken(fine.seconds, fine.metres, kind)

    def start_public(self, contents: bytes) -> Status:
        """Reset, program contents made by ``workouts.public``, GO_IN_USE, then read back.

        Raises ``NotTaken`` when the PM accepts and keeps another workout, as it does with
        calories [real]. The first workout after rowing may start with the old count, the
        same one sent again is right [real]: hence a second try."""
        status = self._start_public(contents)
        goal = workouts.public_goal(contents)
        if goal is None:
            return status
        try:
            self.check_goal(*goal)
        except NotTaken:
            status = self._start_public(contents)
            self.check_goal(*goal)
        return status

    def check_goal(self, goal: workouts.Goal, amount: int) -> None:
        """Does the PM show this goal, before the first stroke? Raises ``NotTaken``.

        It does not say how many calories were asked: only their kind is compared."""
        self._read_until(_shows(goal, amount))

    def _start_public(self, contents: bytes) -> Status:
        self.reset()
        reply = self._link.exchange(contents)
        if not reply.status.accepted:
            raise Refused(reply.status, self.last_error())
        return self._go_in_use()

    def _go_in_use(self) -> Status:
        status = self.send(bytes((Cmd.GO_IN_USE,))).status
        if status.state is not State.IN_USE:
            # Seen in another project: GO_IDLE and GO_IN_USE together succeed then.
            status = self.send(bytes((Cmd.GO_IDLE, Cmd.GO_IN_USE))).status
        return status

    def start(self, frames: Sequence[bytes]) -> None:
        """Send the frames of a proprietary workout. The screen changes a moment later."""
        for contents in frames:
            self.send(contents)
        self._sleep(1.0)

    def terminate(self) -> None:
        self.send(workouts.terminate())

    def show(self, units: workouts.DisplayUnits) -> None:
        """Change the units on the screen."""
        self.send(workouts.display_units(units))


def _shows(goal: workouts.Goal, amount: int) -> _Verdict:
    """Is this goal the one on the screen? On distance or time, the PM gives what is left [real]."""

    def right(fine: readings.Fine, kind: int | None) -> bool:
        if fine.seconds is None or fine.metres is None:
            return False
        if goal is workouts.Goal.TIME:
            return abs(fine.seconds - amount) < 0.05
        if goal is workouts.Goal.DISTANCE:
            return fine.seconds == 0 and abs(fine.metres - amount) < 0.05
        return kind == workouts.FIXED_TYPES[goal] and fine.seconds == fine.metres == 0

    return right
