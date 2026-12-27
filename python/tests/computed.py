"""The Python core behind a text interface: (kind, input) gives one line.

``tests/host/vectors.cpp`` does the same with the C++ core. Both are compared with the
file of vectors, then with each other on random input.
"""

from pathlib import Path

from pm5_csafe import readings, workouts
from pm5_csafe.frame import FrameAssembler, FrameError, decode, encode
from pm5_csafe.reply import answers, parse_contents
from pm5_csafe.workouts import Goal, Interval

VECTORS = Path(__file__).parents[2] / "vectors" / "vectors.tsv"


def vectors() -> list[list[str]]:
    lines = VECTORS.read_text().splitlines()
    return [line.split("\t") for line in lines if not line.startswith("#")]


def _hex(data: bytes, gap: str = " ") -> str:
    return (data.hex(gap) if gap else data.hex()).upper()


def _goal(word: str) -> Goal:
    return Goal[word.upper()]


def _workout(route: str, text: str) -> str:
    if route == "variable":
        parts = [part.split() for part in text.split(",")]
        sequence = [Interval(_goal(g), int(amount), int(rest)) for g, amount, rest in parts]
        return " / ".join(_hex(c) for c in workouts.variable_intervals(sequence))
    word, amount, extra = text.split()
    if route == "public":
        return _hex(workouts.public(_goal(word), int(amount), int(extra) or None))
    if route == "fixed":
        frames = workouts.fixed(_goal(word), int(amount), int(extra) or None)
    else:
        frames = workouts.intervals(Interval(_goal(word), int(amount), int(extra)))
    return " / ".join(_hex(c) for c in frames)


def _reply(data: bytes) -> str:
    reply = parse_contents(data)
    text = f"{reply.status.toggle:d} {reply.status.previous.name} {int(reply.status.state)}"
    for item in reply.items:
        wrapper = f"{item.wrapper:02X}:" if item.wrapper is not None else ""
        text += f" | {wrapper}{item.code:02X}={_hex(item.data, '')}"
    return text


def _measurements(data: bytes) -> str:
    m = readings.measurements(parse_contents(data))
    pace = None if m.pace_per_500m is None else round(m.pace_per_500m * 2)
    values = (m.seconds, m.metres, m.calories, pace, m.strokes_per_minute, m.watts, m.heart_rate)
    return " ".join("-" if v is None else str(v) for v in values)


def _fine(data: bytes) -> str:
    f = readings.fine(parse_contents(data))
    values = (f.seconds and f.seconds * 100, f.metres and f.metres * 10)
    return " ".join("-" if v is None else str(round(v)) for v in values)


def _notification(data: bytes) -> str:
    which, data = data[0], data[1:]
    values: tuple[float | None, ...]
    if which == 0x31:
        g = readings.general_status(data)
        values = (g.seconds * 100, g.metres * 10, g.workout_type, g.interval_type)
        values += (g.workout_state, g.rowing, g.stroke_state, g.drag_factor)
    elif which == 0x32:
        a = readings.additional_status_1(data)
        values = (a.seconds * 100, a.metres_per_second * 1000, a.strokes_per_minute, a.heart_rate)
        values += (a.pace_per_500m * 100, a.average_pace_per_500m * 100, a.rest_metres, a.rest_seconds * 100)
    elif which == 0x33:
        b = readings.additional_status_2(data)
        values = (b.seconds * 100, b.interval_count, b.average_watts, b.calories)
    else:
        s = readings.additional_stroke(data)
        values = (s.seconds * 100, s.watts, s.calories_per_hour, s.stroke_count)
    return " ".join("-" if v is None else str(round(v)) for v in values)


def _assemble(data: bytes) -> str:
    assembler = FrameAssembler()
    frames = assembler.feed(data)
    return "".join(_hex(f) + " / " for f in frames) + f"truncated {assembler.truncated}"


def _decode(data: bytes) -> str:
    frame = decode(data)
    head = ""
    if frame.destination is not None:
        head = f"{frame.destination:02X} {frame.source:02X} | "
    return head + _hex(frame.contents)


def _answers(text: str) -> str:
    before, sent, reply = text.split("|")
    toggle = None if before == "-" else before == "1"
    return "yes" if answers(parse_contents(bytes.fromhex(reply)), bytes.fromhex(sent), toggle) else "no"


def compute(kind: str, text: str) -> str:
    if kind in ("public", "fixed", "interval", "variable"):
        try:
            return _workout(kind, text)
        except ValueError:
            return "error"
    if kind == "answers":
        return _answers(text)
    if kind == "units":
        return _hex(workouts.display_units(workouts.DisplayUnits(int(text))))
    if kind == "terminate":
        return _hex(workouts.terminate())
    if kind == "just_row":
        return _hex(workouts.just_row()[0])
    data = bytes.fromhex(text)
    if kind == "encode":
        return _or_reason(lambda: _hex(encode(data)))
    if kind == "encode_to":
        return _or_reason(lambda: _hex(encode(data[2:], data[0], data[1])))
    if kind == "notification":
        try:
            return _notification(data)
        except ValueError:
            return "error"
    others = {
        "decode": _decode,
        "assemble": _assemble,
        "reply": _reply,
        "measurements": _measurements,
        "fine": _fine,
    }
    return _or_reason(lambda: others[kind](data))


def _or_reason(work) -> str:
    try:
        return work()
    except FrameError as error:
        return f"error {error.reason}"
