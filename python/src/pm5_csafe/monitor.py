"""The usual tasks, over any link."""

import time
from collections.abc import Callable, Sequence

from pm5_csafe import readings, workouts
from pm5_csafe.commands import Cmd
from pm5_csafe.error_codes import ERRORS
from pm5_csafe.link import Link
from pm5_csafe.reply import Reply, State, Status


class Refused(Exception):  # noqa: N818 - a verdict of the PM, not a failure of ours
    """The PM answered no."""

    def __init__(self, status: Status, error: int | None = None) -> None:
        super().__init__(status, error)
        self.status = status
        self.error = error

    def __str__(self) -> str:
        text = f"{self.status.previous.name} in state {getattr(self.status.state, 'name', self.status.state)}"
        if self.error:
            text += f", error {self.error}: {ERRORS.get(self.error, 'see the official list')}"
        if self.status.state is State.OFFLINE:
            text += ": someone rowed, press Menu on the monitor or call terminate()"
        return text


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


_TYPES = frozenset(workouts.WorkoutType)
_READINGS, _READING_STEP = 11, 0.2
"""The PM still gives the previous goal for up to a second [real]: look for two."""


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
        fine, kind = readings.Fine(None, None), None
        for attempt in range(_READINGS):
            if attempt:
                self._sleep(_READING_STEP)
            reply = self._link.exchange(readings.TAKEN)
            fine, kind = readings.fine(reply), readings.workout_type(reply)
            if _shows(goal, amount, fine, kind):
                return
        raise NotTaken(fine.seconds, fine.metres, kind)

    def _start_public(self, contents: bytes) -> Status:
        self.reset()
        reply = self._link.exchange(contents)
        if not reply.status.accepted:
            raise Refused(reply.status, self.last_error())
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


def _shows(goal: workouts.Goal, amount: int, fine: readings.Fine, kind: int | None) -> bool:
    """On a goal of distance or time, the PM gives what is left [real]."""
    if fine.seconds is None or fine.metres is None:
        return False
    if goal is workouts.Goal.TIME:
        return abs(fine.seconds - amount) < 0.05
    if goal is workouts.Goal.DISTANCE:
        return fine.seconds == 0 and abs(fine.metres - amount) < 0.05
    return kind == workouts.WorkoutType.CALORIES and fine.seconds == fine.metres == 0
