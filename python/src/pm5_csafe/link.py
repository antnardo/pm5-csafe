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
    """Context manager and trace."""

    def __init__(self, trace: Trace | None = None) -> None:
        self.trace = trace

    def _note(self, direction: str, data: bytes) -> None:
        if self.trace is not None:
            self.trace(direction, data)

    def open(self) -> Self:
        return self

    def close(self) -> None:
        return None

    def __enter__(self) -> Self:
        return self.open()

    def __exit__(self, *_: object) -> None:
        self.close()


def print_trace(direction: str, data: bytes) -> None:
    """A trace that prints the bytes in hexadecimal."""
    print(direction, data.hex(" ").upper())
