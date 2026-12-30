"""Command codes, and the helpers that lay them out in frame contents.

A code of 0x80 or more is a short command: one byte. A code below 0x80 is a long
command: code, byte count, data. A wrapper is a long command whose data is itself a
list of commands, read with another table of codes.
"""

from collections.abc import Iterable, Iterator
from enum import IntEnum

from pm5_csafe.frame import MAX_FRAME, FrameError, encode


class Cmd(IntEnum):
    """Public commands, valid directly in a frame."""

    GET_STATUS = 0x80
    RESET = 0x81
    GO_IDLE = 0x82
    GO_HAVE_ID = 0x83
    GO_IN_USE = 0x85
    GO_FINISHED = 0x86
    GO_READY = 0x87
    BAD_ID = 0x88
    GET_VERSION = 0x91
    GET_ID = 0x92
    GET_UNITS = 0x93
    GET_SERIAL = 0x94
    GET_ODOMETER = 0x9B
    GET_ERROR_CODE = 0x9C
    GET_TIME = 0xA0
    GET_DISTANCE = 0xA1
    GET_CALORIES = 0xA3
    GET_PROGRAM = 0xA4
    GET_PACE = 0xA6
    GET_CADENCE = 0xA7
    GET_HEART_RATE = 0xB0
    GET_POWER = 0xB4

    SET_CLOCK = 0x11
    SET_DATE = 0x12
    SET_TIMEOUT = 0x13
    SET_TIME_GOAL = 0x20
    SET_DISTANCE_GOAL = 0x21
    SET_CALORIE_GOAL = 0x23
    SET_PROGRAM = 0x24
    SET_POWER_GOAL = 0x34
    GET_CAPABILITIES = 0x70


class Wrapper(IntEnum):
    """Long commands that carry PM-specific commands."""

    PUBLIC = 0x1A
    """Few commands, open on every interface. Little-endian."""
    SET_CONFIG = 0x76
    """The proprietary set, like the three below. Big-endian."""
    SET_DATA = 0x77
    GET_CONFIG = 0x7E
    GET_DATA = 0x7F


class Pm(IntEnum):
    """PM-specific commands, valid only inside a wrapper."""

    SET_WORKOUT_TYPE = 0x01
    SET_WORKOUT_DURATION = 0x03
    SET_REST_DURATION = 0x04
    SET_SPLIT_DURATION = 0x05
    SET_TARGET_PACE = 0x06
    SET_TARGET_WATTS = 0x15
    SET_TARGET_CALORIES_PER_HOUR = 0x16
    SET_SCREEN_STATE = 0x13
    CONFIGURE_WORKOUT = 0x14
    SET_INTERVAL_TYPE = 0x17
    SET_INTERVAL_COUNT = 0x18
    GET_FORCE_PLOT = 0x6B
    GET_HEARTBEATS = 0x6C

    GET_SCREEN_STATUS = 0x86
    GET_WORKOUT_TYPE = 0x89
    GET_WORKOUT_STATE = 0x8D
    GET_BATTERY = 0x97
    GET_INTERVAL_TYPE = 0x8E
    GET_INTERVAL_COUNT = 0x9F
    GET_WORK_TIME = 0xA0
    GET_WORK_DISTANCE = 0xA3
    GET_STROKE_STATE = 0xBF
    GET_DRAG_FACTOR = 0xC1
    GET_ERROR_VALUE = 0xC9
    GET_REST_TIME = 0xCF
    GET_MACHINE_TYPE = 0xED


class Units(IntEnum):
    """Unit codes. The document shows kilometres and watts, the others were seen elsewhere."""

    KILOMETRES = 0x21
    WATTS = 0x58
    METRES = 0x24
    SECONDS_PER_KM = 0x39


SHORT = 0x80
WRAPPERS = frozenset(Wrapper)

# Inside a wrapper, long commands from this code on are reads: they return data.
FIRST_LONG_READ = 0x50
# Inside a wrapper, these short commands are writes: they return no data.
SHORT_WRITES = frozenset({*range(0xD0, 0xDA), 0xE0, 0xE1})
# And these long writes do return data, after a byte count: a result, or bytes written.
LONG_WRITES_WITH_DATA = frozenset({0x1A, 0x34, 0x36})
# RESET to BAD_ID and GET_STATUS answer with the status byte alone.
LAST_STATE_COMMAND = 0x88


def long(code: int, data: bytes = b"") -> bytes:
    """A long command: code, byte count, data."""
    if code >= SHORT:
        raise ValueError(f"0x{code:02X} is a short command: it takes no data")
    if len(data) > 0xFF:
        raise ValueError("a command carries 255 bytes of data at most")
    return bytes((code, len(data))) + data


def wrap(wrapper: Wrapper, *commands: int | bytes) -> bytes:
    """Put PM-specific commands, short codes or laid out long ones, in a wrapper."""
    inner = b"".join(c if isinstance(c, bytes) else bytes((c,)) for c in commands)
    return long(wrapper, inner)


def split(contents: bytes) -> Iterator[tuple[int, bytes]]:
    """Cut contents into (code, data). Wrappers are left whole."""
    i = 0
    while i < len(contents):
        code = contents[i]
        if code >= SHORT:
            yield code, b""
            i += 1
            continue
        if i + 1 >= len(contents) or i + 2 + contents[i + 1] > len(contents):
            raise ValueError(f"command 0x{code:02X} is cut short")
        end = i + 2 + contents[i + 1]
        yield code, contents[i + 2 : end]
        i = end


def pack(commands: Iterable[bytes], wrapper: Wrapper | None = None) -> list[bytes]:
    """Share commands between as few frames as possible, never cutting one in two.

    Returns the contents of each frame, wrapped if a wrapper is given. The order is
    kept. Stuffing is counted: a frame that looks short enough may not be.
    """

    def laid_out(group: bytes) -> bytes:
        return group if wrapper is None else wrap(wrapper, group)

    def fits(group: bytes) -> bool:
        try:
            encode(laid_out(group))
        except FrameError:
            return False
        return True

    groups: list[bytes] = []
    current = b""
    for command in commands:
        if not fits(command):
            raise FrameError("length", f"one command alone exceeds a frame of {MAX_FRAME} bytes")
        if current and not fits(current + command):
            groups.append(current)
            current = b""
        current += command
    if current:
        groups.append(current)
    return [laid_out(group) for group in groups]
