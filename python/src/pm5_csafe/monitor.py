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
        """Reset, program contents made by ``workouts.public``, then GO_IN_USE."""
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
