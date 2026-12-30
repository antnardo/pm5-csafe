"""Numbers: the measurements in a CSAFE reply, and the Bluetooth notifications."""

from dataclasses import dataclass
from enum import IntEnum

from pm5_csafe.commands import Cmd, Pm, Wrapper, wrap
from pm5_csafe.reply import Reply

IDENTITY = bytes((Cmd.GET_VERSION, Cmd.GET_SERIAL))
"""Contents to send for ``identity``."""

MEASUREMENTS = bytes(
    (
        Cmd.GET_TIME,
        Cmd.GET_DISTANCE,
        Cmd.GET_CALORIES,
        Cmd.GET_PACE,
        Cmd.GET_CADENCE,
        Cmd.GET_POWER,
        Cmd.GET_HEART_RATE,
    )
)
"""Contents to send for ``measurements``."""

ERROR_VALUE = wrap(Wrapper.PUBLIC, Pm.GET_ERROR_VALUE)
"""Contents to send for ``error_value``."""


FINE = wrap(Wrapper.PUBLIC, bytes((Pm.GET_WORK_TIME, Pm.GET_WORK_DISTANCE)))
"""Contents to send for ``fine``."""


TAKEN = wrap(Wrapper.PUBLIC, bytes((Pm.GET_WORK_TIME, Pm.GET_WORK_DISTANCE, Pm.GET_WORKOUT_TYPE)))
"""Contents to send for ``fine`` and ``workout_type`` at once."""


class WorkoutState(IntEnum):
    WAIT_TO_BEGIN = 0
    ROWING = 1
    COUNTDOWN_PAUSE = 2
    INTERVAL_REST = 3
    INTERVAL_WORK_TIME = 4
    INTERVAL_WORK_DISTANCE = 5
    REST_END_TO_WORK_TIME = 6
    REST_END_TO_WORK_DISTANCE = 7
    WORK_TIME_TO_REST = 8
    WORK_DISTANCE_TO_REST = 9
    ENDED = 10
    TERMINATED = 11
    LOGGED = 12
    REARM = 13


class StrokeState(IntEnum):
    WAITING_FOR_MINIMUM_SPEED = 0
    WAITING_TO_ACCELERATE = 1
    DRIVING = 2
    DWELLING = 3
    RECOVERY = 4


@dataclass(frozen=True)
class Identity:
    manufacturer: int
    model: int
    hardware: int
    firmware: int
    serial: str


@dataclass(frozen=True)
class Measurements:
    """None means that the PM did not answer that question, which is not zero."""

    seconds: int | None
    metres: int | None
    calories: int | None
    pace_per_500m: float | None
    strokes_per_minute: int | None
    watts: int | None
    heart_rate: int | None


@dataclass(frozen=True)
class Fine:
    """Hundredths of a second and decimetres.

    ``metres`` is what REMAINS when the workout has a distance goal, and what has been
    rowed when it has none.
    """

    seconds: float | None
    metres: float | None


def _little(data: bytes | None, size: int = 2) -> int | None:
    if data is None or len(data) < size:
        return None
    return int.from_bytes(data[:size], "little")


def identity(reply: Reply) -> Identity | None:
    version, serial = reply.get(Cmd.GET_VERSION), reply.get(Cmd.GET_SERIAL)
    if version is None or serial is None or len(version) < 7:
        return None
    return Identity(
        manufacturer=version[0],
        model=version[2],
        hardware=int.from_bytes(version[3:5], "little"),
        firmware=int.from_bytes(version[5:7], "little"),
        serial=serial.decode("ascii", "replace"),
    )


def _with_fraction(data: bytes | None) -> int | None:
    """Four bytes that move with whole units, then one that holds the rest."""
    if data is None or len(data) < 5:
        return None
    return int.from_bytes(data[:4], "little") + data[4]


def fine(reply: Reply) -> Fine:
    clock = _with_fraction(reply.get(Pm.GET_WORK_TIME, Wrapper.PUBLIC))
    distance = _with_fraction(reply.get(Pm.GET_WORK_DISTANCE, Wrapper.PUBLIC))
    return Fine(None if clock is None else clock / 100, None if distance is None else distance / 10)


def workout_type(reply: Reply) -> int | None:
    """The kind of workout on the screen, a ``workouts.WorkoutType``."""
    return _little(reply.get(Pm.GET_WORKOUT_TYPE, Wrapper.PUBLIC), 1)


def measurements(reply: Reply) -> Measurements:
    clock = reply.get(Cmd.GET_TIME)
    # Seconds per KILOMETRE. The official document does not say so.
    per_km = _little(reply.get(Cmd.GET_PACE))
    return Measurements(
        seconds=clock[0] * 3600 + clock[1] * 60 + clock[2] if clock and len(clock) >= 3 else None,
        metres=_little(reply.get(Cmd.GET_DISTANCE)),
        calories=_little(reply.get(Cmd.GET_CALORIES)),
        pace_per_500m=None if per_km is None else per_km / 2,
        strokes_per_minute=_little(reply.get(Cmd.GET_CADENCE)),
        watts=_little(reply.get(Cmd.GET_POWER)),
        heart_rate=_little(reply.get(Cmd.GET_HEART_RATE), 1),
    )


def error_value(reply: Reply) -> int | None:
    """The code behind a refused workout. 0 when there is none."""
    return _little(reply.get(Pm.GET_ERROR_VALUE, Wrapper.PUBLIC))


# ── Bluetooth notifications, all little-endian ────────────────────────────────


@dataclass(frozen=True)
class GeneralStatus:
    """Characteristic 0x0031, 19 bytes."""

    seconds: float
    metres: float
    workout_type: int
    interval_type: int
    workout_state: int
    rowing: bool
    stroke_state: int
    drag_factor: int


@dataclass(frozen=True)
class AdditionalStatus1:
    """Characteristic 0x0032, 17 bytes."""

    seconds: float
    metres_per_second: float
    strokes_per_minute: int
    heart_rate: int | None
    pace_per_500m: float
    average_pace_per_500m: float
    rest_metres: int
    rest_seconds: float


@dataclass(frozen=True)
class AdditionalStatus2:
    """Characteristic 0x0033, 20 bytes."""

    seconds: float
    interval_count: int
    average_watts: int
    calories: int


@dataclass(frozen=True)
class AdditionalStroke:
    """Characteristic 0x0036, 15 bytes, or 18 on recent firmware."""

    seconds: float
    watts: int
    calories_per_hour: int
    stroke_count: int


def _need(data: bytes, size: int) -> None:
    if len(data) < size:
        raise ValueError(f"notification of {len(data)} bytes, {size} expected")


def _at(data: bytes, start: int, size: int) -> int:
    return int.from_bytes(data[start : start + size], "little")


def general_status(data: bytes) -> GeneralStatus:
    _need(data, 19)
    return GeneralStatus(
        seconds=_at(data, 0, 3) / 100,
        metres=_at(data, 3, 3) / 10,
        workout_type=data[6],
        interval_type=data[7],
        workout_state=data[8],
        rowing=bool(data[9]),
        stroke_state=data[10],
        drag_factor=data[18],
    )


def additional_status_1(data: bytes) -> AdditionalStatus1:
    _need(data, 17)
    return AdditionalStatus1(
        seconds=_at(data, 0, 3) / 100,
        metres_per_second=_at(data, 3, 2) / 1000,
        strokes_per_minute=data[5],
        heart_rate=None if data[6] == 0xFF else data[6],
        pace_per_500m=_at(data, 7, 2) / 100,
        average_pace_per_500m=_at(data, 9, 2) / 100,
        rest_metres=_at(data, 11, 2),
        rest_seconds=_at(data, 13, 3) / 100,
    )


def additional_status_2(data: bytes) -> AdditionalStatus2:
    _need(data, 20)
    return AdditionalStatus2(
        seconds=_at(data, 0, 3) / 100,
        interval_count=data[3],
        average_watts=_at(data, 4, 2),
        calories=_at(data, 6, 2),
    )


def additional_stroke(data: bytes) -> AdditionalStroke:
    _need(data, 15)
    return AdditionalStroke(
        seconds=_at(data, 0, 3) / 100,
        watts=_at(data, 3, 2),
        calories_per_hour=_at(data, 5, 2),
        stroke_count=_at(data, 7, 2),
    )
