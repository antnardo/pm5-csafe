"""Say what each byte of a frame is for.

``python -m pm5_csafe F1 91 91 F2`` prints the same thing in a terminal.
"""

from enum import IntEnum

from pm5_csafe.commands import SHORT, WRAPPERS, Cmd, Pm, Wrapper, split
from pm5_csafe.frame import EXTENDED_START, decode, stuff
from pm5_csafe.reply import Item, State, Status, parse_contents

Line = tuple[bytes, str]


def _name(table: type[IntEnum], code: int) -> str:
    return table(code).name if code in table else f"unknown command 0x{code:02X}"


def _request(contents: bytes) -> list[Line]:
    lines: list[Line] = []
    for code, data in split(contents):
        if code >= SHORT:
            lines.append((bytes((code,)), _name(Cmd, code)))
            continue
        head = bytes((code, len(data)))
        if code not in WRAPPERS:
            lines.append((head, f"{_name(Cmd, code)}, {len(data)} bytes of data"))
            lines.append((data, "data"))
            continue
        lines.append((head, f"wrapper {Wrapper(code).name}, {len(data)} bytes inside"))
        for sub, sub_data in split(data):
            if sub >= SHORT:
                lines.append((bytes((sub,)), f"  {_name(Pm, sub)}"))
            else:
                lines.append(
                    (bytes((sub, len(sub_data))), f"  {_name(Pm, sub)}, {len(sub_data)} bytes of data")
                )
                lines.append((sub_data, "  data"))
    return lines


def _item(item: Item, bare: bool) -> list[Line]:
    table, margin = (Cmd, "") if item.wrapper is None else (Pm, "  ")
    if bare:
        return [(bytes((item.code,)), f"{margin}{_name(table, item.code)}: done")]
    head = bytes((item.code, len(item.data)))
    return [
        (head, f"{margin}{_name(table, item.code)} returns {len(item.data)} bytes"),
        (item.data, f"{margin}data"),
    ]


def _reply(contents: bytes) -> list[Line]:
    status = Status(contents[0])
    state = status.state.name if isinstance(status.state, State) else str(status.state)
    lines = [
        (contents[:1], f"status: frame {status.previous.name}, state {state}, bit 7 = {status.toggle:d}")
    ]
    position, wrapper_end = 1, 1
    for item in parse_contents(contents).items:
        if item.wrapper is not None and position >= wrapper_end:
            size = contents[position + 1]
            name = Wrapper(item.wrapper).name
            lines.append((contents[position : position + 2], f"wrapper {name}, {size} bytes inside"))
            position += 2
            wrapper_end = position + size
        full = bytes((item.code, len(item.data))) + item.data
        bare = not item.data and contents[position : position + 2] != full
        lines += _item(item, bare)
        position += 1 if bare else len(full)
    return lines


def explain(raw: bytes, reply: bool = False) -> list[Line]:
    """Pairs of (bytes as they travel, meaning), in the order of the frame."""
    frame = decode(raw)
    lines: list[Line] = [(raw[:1], "start, extended frame" if raw[0] == EXTENDED_START else "start")]
    if frame.destination is not None and frame.source is not None:
        lines.append((bytes((frame.destination,)), "destination address"))
        lines.append((bytes((frame.source,)), "source address"))
    lines += _reply(frame.contents) if reply else _request(frame.contents)
    value = 0
    for byte in frame.contents:
        value ^= byte
    lines.append((bytes((value,)), "checksum"))
    return [lines[0], *((stuff(data), text) for data, text in lines[1:] if data), (b"\xf2", "stop")]


def text(raw: bytes, reply: bool = False) -> str:
    """The explanation, one line per group of bytes."""
    return "\n".join(f"{data.hex(' ').upper():<18} {meaning}" for data, meaning in explain(raw, reply))
