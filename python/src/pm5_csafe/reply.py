"""What a PM answers: a status byte, then the answer of each command.

A read returns ``code count data``. A write returns its code ALONE, without a count.
A state command such as RESET, or a refused frame, returns nothing but the status.
"""

import contextlib
from collections.abc import Iterator
from dataclasses import dataclass
from enum import IntEnum

from pm5_csafe.commands import (
    FIRST_LONG_READ,
    LAST_STATE_COMMAND,
    LONG_WRITES_WITH_DATA,
    SHORT,
    SHORT_WRITES,
    WRAPPERS,
    Cmd,
    Wrapper,
    split,
)
from pm5_csafe.frame import FrameError, decode


class State(IntEnum):
    """Bits 3 to 0 of the status byte: the public state machine."""

    ERROR = 0
    READY = 1
    IDLE = 2
    HAVE_ID = 3
    IN_USE = 5
    PAUSED = 6
    FINISHED = 7
    MANUAL = 8
    OFFLINE = 9


class Previous(IntEnum):
    """Bits 5 and 4 of the status byte: what became of the frame."""

    OK = 0x00
    REJECTED = 0x10
    BAD = 0x20
    NOT_READY = 0x30


@dataclass(frozen=True)
class Status:
    """The status byte."""

    byte: int

    @property
    def toggle(self) -> bool:
        """Bit 7, which alternates from one frame to the next."""
        return bool(self.byte & 0x80)

    @property
    def previous(self) -> Previous:
        return Previous(self.byte & 0x30)

    @property
    def accepted(self) -> bool:
        return self.previous is Previous.OK

    @property
    def state(self) -> State | int:
        """A ``State``, or the bare number if the PM returns one we do not know."""
        number = self.byte & 0x0F
        return State(number) if number in State else number


@dataclass(frozen=True)
class Item:
    """The answer of one command. ``wrapper`` is None for a public command."""

    code: int
    data: bytes = b""
    wrapper: int | None = None


@dataclass(frozen=True)
class Reply:
    """A decoded answer."""

    status: Status
    items: tuple[Item, ...] = ()

    def get(self, code: int, wrapper: int | None = None) -> bytes | None:
        """The data a command returned, or None if the reply does not mention it."""
        for item in self.items:
            if item.code == code and item.wrapper == wrapper:
                return item.data
        return None


def _is_bare(code: int, wrapper: int | None) -> bool:
    """Does this command answer with its code alone?"""
    if wrapper is not None:
        if wrapper != Wrapper.PUBLIC and code in LONG_WRITES_WITH_DATA:
            return False
        return code < FIRST_LONG_READ or code in SHORT_WRITES
    return code < SHORT and code not in WRAPPERS and code != Cmd.GET_CAPABILITIES


def _items(data: bytes, wrapper: int | None) -> list[Item]:
    items: list[Item] = []
    i = 0
    while i < len(data):
        code = data[i]
        if _is_bare(code, wrapper):
            items.append(Item(code, b"", wrapper))
            i += 1
            continue
        if i + 1 >= len(data) or i + 2 + data[i + 1] > len(data):
            raise FrameError("length", f"the answer of command 0x{code:02X} is cut short")
        end = i + 2 + data[i + 1]
        if wrapper is None and code in WRAPPERS:
            items += _items(data[i + 2 : end], code)
        else:
            items.append(Item(code, data[i + 2 : end], wrapper))
        i = end
    return items


def parse_contents(contents: bytes) -> Reply:
    """Read the contents of a reply, once out of its frame."""
    if not contents:
        raise FrameError("empty", "a reply needs a status byte")
    return Reply(Status(contents[0]), tuple(_items(contents[1:], None)))


def parse(raw: bytes) -> Reply:
    """Read a reply frame."""
    return parse_contents(decode(raw).contents)


def _whole(contents: bytes) -> Iterator[tuple[int, bytes]]:
    """The commands that are whole. One cut short ends the list: the frame was sent."""
    with contextlib.suppress(ValueError):
        yield from split(contents)


def _requested(contents: bytes) -> tuple[set[tuple[int | None, int]], set[tuple[int | None, int]]]:
    """(codes that must come back with data, every code that may come back)."""
    reads: set[tuple[int | None, int]] = set()
    known: set[tuple[int | None, int]] = set()
    for code, data in _whole(contents):
        if code in WRAPPERS:
            for sub, _ in _whole(data):
                known.add((code, sub))
                if not _is_bare(sub, code):
                    reads.add((code, sub))
        else:
            known.add((None, code))
            if not _is_bare(code, None) and not SHORT <= code <= LAST_STATE_COMMAND:
                reads.add((None, code))
    return reads, known


_RESET_ALONE = b"\x81"


def answers(reply: Reply, contents: bytes, previous_toggle: bool | None = None) -> bool:
    """Is this the reply to ``contents``, rather than an older one?

    ``previous_toggle`` is bit 7 of the last reply accepted; None skips that check.
    On a real PM5 it changes with each accepted frame, stays as it was on a refusal, and
    is always 1 after RESET.
    """
    if previous_toggle is not None:
        changed = reply.status.accepted
        expected = bytes(contents) == _RESET_ALONE or previous_toggle != changed
        if reply.status.toggle != (expected if changed else previous_toggle):
            return False
    if not reply.status.accepted:
        return True
    reads, known = _requested(contents)
    returned = {(item.wrapper, item.code) for item in reply.items}
    if reads:
        return bool(reads & returned)
    return returned <= known


def answers_or_skips(reply: Reply, contents: bytes, previous_toggle: bool | None = None) -> bool:
    """``answers``, or the lone status a PM returns when it knows none of the commands.

    A real PM5 skips an unknown command and says that all is well. Such a reply names
    nothing: use this only when an older reply cannot be taken for it, because the queue was
    emptied first or because bit 7 is checked."""
    if answers(reply, contents, previous_toggle):
        return True
    if bytes(contents) == _RESET_ALONE:
        return False
    return not reply.items and answers(reply, bytes((Cmd.GET_STATUS,)), previous_toggle)
