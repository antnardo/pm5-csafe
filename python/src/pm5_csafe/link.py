"""What every link offers, and the trace shared by both transports."""

from collections.abc import Callable
from typing import Protocol, Self

from pm5_csafe.reply import Reply

Trace = Callable[[str, bytes], None]
"""Called with ``">"`` for bytes sent, ``"<"`` for bytes received, as they pass. Then with
``"x"`` for a whole frame that did not answer the question, ``"?"`` for a damaged one."""


class Link(Protocol):
    """A way to reach a PM: USB, Bluetooth, or the simulator."""

    def open(self) -> Self: ...

    def close(self) -> None: ...

    def exchange(self, contents: bytes) -> Reply:
        """Send one frame, return ITS reply. TimeoutError when none comes."""
        ...


class LinkBase:
    """Context manager, trace, and what to do each time the link opens."""

    def __init__(self, trace: Trace | None = None) -> None:
        self.trace = trace
        self.on_open: Callable[[Self], None] | None = None
        """Called with the link at the end of every ``open()``, before anyone else uses it:
        check the serial number, set the units... If it raises, the link closes and
        ``open()`` raises the same error."""

    def _ready(self) -> Self:
        """The end of ``open()``."""
        if self.on_open is not None:
            try:
                self.on_open(self)
            except BaseException:
                self.close()
                raise
        return self

    def _note(self, direction: str, data: bytes) -> None:
        if self.trace is not None:
            self.trace(direction, data)

    def open(self) -> Self:
        return self._ready()

    def close(self) -> None:
        return None

    def __enter__(self) -> Self:
        return self.open()

    def __exit__(self, *_: object) -> None:
        self.close()


def print_trace(direction: str, data: bytes) -> None:
    """A trace that prints the bytes in hexadecimal."""
    print(direction, data.hex(" ").upper())
