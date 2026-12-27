"""CSAFE frames: bytes on the wire, in both directions.

A standard frame is ``F1 contents checksum F2``. An extended frame is
``F0 destination source contents checksum F2``. The checksum is the XOR of the
contents alone, taken before stuffing. Any byte from F0 to F3 found between the
flags, checksum and addresses included, travels as ``F3`` then its low two bits.
"""

from dataclasses import dataclass

EXTENDED_START = 0xF0
STANDARD_START = 0xF1
STOP = 0xF2
STUFF = 0xF3

MAX_FRAME = 120
"""Longest frame a PM accepts, flags and stuffing included."""

HOST_ADDRESS = 0x00
DEFAULT_ADDRESS = 0xFD
BROADCAST_ADDRESS = 0xFF


class FrameError(ValueError):
    """The bytes are not a valid frame. ``reason`` is one of the ``REASONS``."""

    REASONS = ("start", "stop", "stuffing", "checksum", "empty", "length")

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class Frame:
    """A decoded frame. The addresses are None in a standard frame."""

    contents: bytes
    destination: int | None = None
    source: int | None = None


def checksum(contents: bytes) -> int:
    """XOR of the contents, before stuffing."""
    value = 0
    for byte in contents:
        value ^= byte
    return value


def stuff(data: bytes) -> bytes:
    """Escape the four reserved bytes."""
    out = bytearray()
    for byte in data:
        if EXTENDED_START <= byte <= STUFF:
            out += bytes((STUFF, byte & 0x03))
        else:
            out.append(byte)
    return bytes(out)


def unstuff(data: bytes) -> bytes:
    """Undo ``stuff``. A stuffing flag must be followed by 0, 1, 2 or 3."""
    out = bytearray()
    source = iter(data)
    for byte in source:
        if byte == STUFF:
            low = next(source, None)
            if low is None or low > 3:
                raise FrameError("stuffing", "F3 is not followed by 00, 01, 02 or 03")
            byte = EXTENDED_START | low
        out.append(byte)
    return bytes(out)


def encode(contents: bytes, destination: int | None = None, source: int = HOST_ADDRESS) -> bytes:
    """Wrap contents in a frame: standard, or extended when a destination is given."""
    if not contents:
        raise FrameError("empty", "a frame needs at least one byte of contents")
    if destination is None:
        head, addresses = STANDARD_START, b""
    else:
        head, addresses = EXTENDED_START, bytes((destination, source))
    body = stuff(addresses + contents + bytes((checksum(contents),)))
    frame = bytes((head,)) + body + bytes((STOP,))
    if len(frame) > MAX_FRAME:
        raise FrameError("length", f"the frame takes {len(frame)} bytes, the limit is {MAX_FRAME}")
    return frame


def decode(raw: bytes) -> Frame:
    """Read one frame. Bytes after the stop flag are ignored: USB reports are padded."""
    if not raw or raw[0] not in (EXTENDED_START, STANDARD_START):
        raise FrameError("start", "the frame does not begin with F0 or F1")
    stop = raw.find(STOP, 1)
    if stop < 0:
        raise FrameError("stop", "no stop flag F2")
    body = unstuff(raw[1:stop])
    destination = source = None
    if raw[0] == EXTENDED_START:
        if len(body) < 2:
            raise FrameError("empty", "the addresses are missing")
        destination, source, body = body[0], body[1], body[2:]
    if len(body) < 2:
        raise FrameError("empty", "no contents")
    if checksum(body) != 0:  # contents XOR their own checksum
        raise FrameError("checksum", "wrong checksum")
    return Frame(body[:-1], destination, source)


class FrameAssembler:
    """Rebuild whole frames from the pieces a link delivers.

    A start flag never appears inside a frame, so one met halfway means that the end
    of the previous frame was lost: the assembler starts again from there.
    """

    def __init__(self) -> None:
        self._buffer = bytearray()
        self.truncated = 0
        """Frames whose end never came."""

    def feed(self, piece: bytes) -> list[bytes]:
        """Add a piece, return the frames it completes."""
        frames = []
        for byte in piece:
            if byte in (EXTENDED_START, STANDARD_START):
                self.truncated += bool(self._buffer)
                self._buffer = bytearray((byte,))
            elif self._buffer:
                self._buffer.append(byte)
                if byte == STOP:
                    frames.append(bytes(self._buffer))
                    self._buffer.clear()
                elif len(self._buffer) >= 2 * MAX_FRAME:
                    self.truncated += 1
                    self._buffer.clear()
        return frames


def chunks(frame: bytes, size: int = 20) -> list[bytes]:
    """Cut a frame into Bluetooth writes of ``size`` bytes at most."""
    return [frame[i : i + size] for i in range(0, len(frame), size)]
