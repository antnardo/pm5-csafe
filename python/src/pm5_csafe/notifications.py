"""The other Bluetooth notifications: strokes, splits, end of workout, force curve.

Those of the ordinary measurements are in ``readings``. ``DECODERS`` holds them all. The
layouts come from the official Bluetooth document, revision 1.30: none of those below has
been checked on a real monitor [assumed]. A layout longer than expected is accepted.
"""

from collections.abc import Callable
from dataclasses import dataclass

from pm5_csafe import readings


@dataclass(frozen=True)
class Stroke:
    """Characteristic 0x0035, 20 bytes [p. 17]."""

    seconds: float
    metres: float
    drive_metres: float
    drive_seconds: float
    recovery_seconds: float
    stroke_metres: float
    peak_force_pounds: float
    average_force_pounds: float
    work_joules: float
    stroke_count: int


@dataclass(frozen=True)
class SplitData:
    """Characteristic 0x0037, 18 bytes [p. 19]: one split or interval."""

    seconds: float
    metres: float
    split_seconds: float
    split_metres: int
    rest_seconds: int
    rest_metres: int
    interval_type: int
    number: int


@dataclass(frozen=True)
class AdditionalSplit:
    """Characteristic 0x0038, 19 bytes [p. 20]."""

    seconds: float
    strokes_per_minute: int
    work_heart_rate: int
    rest_heart_rate: int
    pace_per_500m: float
    calories: int
    calories_per_hour: int
    metres_per_second: float
    watts: int
    drag_factor: int
    number: int
    machine_type: int


@dataclass(frozen=True)
class Summary:
    """Characteristic 0x0039, 20 bytes [p. 21]. Date and time as the PM packs them."""

    log_date: int
    log_time: int
    seconds: float
    metres: float
    strokes_per_minute: int
    ending_heart_rate: int
    average_heart_rate: int
    lowest_heart_rate: int
    highest_heart_rate: int
    drag_factor: int
    recovery_heart_rate: int
    """0: not known. The PM sends the summary again a minute after the end, with it."""
    workout_type: int
    pace_per_500m: float


@dataclass(frozen=True)
class AdditionalSummary:
    """Characteristic 0x003A, 19 bytes [p. 22]."""

    log_date: int
    log_time: int
    interval_type: int
    split_size: int
    """Metres or seconds, after the kind of workout."""
    split_count: int
    calories: int
    watts: int
    rest_metres: int
    rest_seconds: int
    calories_per_hour: int


def _at(data: bytes, start: int, size: int) -> int:
    return int.from_bytes(data[start : start + size], "little")


def _need(data: bytes, size: int) -> None:
    if len(data) < size:
        raise ValueError(f"notification of {len(data)} bytes, {size} expected")


def stroke(data: bytes) -> Stroke:
    _need(data, 20)
    return Stroke(
        seconds=_at(data, 0, 3) / 100,
        metres=_at(data, 3, 3) / 10,
        drive_metres=data[6] / 100,
        drive_seconds=data[7] / 100,
        recovery_seconds=_at(data, 8, 2) / 100,
        stroke_metres=_at(data, 10, 2) / 100,
        peak_force_pounds=_at(data, 12, 2) / 10,
        average_force_pounds=_at(data, 14, 2) / 10,
        work_joules=_at(data, 16, 2) / 10,
        stroke_count=_at(data, 18, 2),
    )


def split_data(data: bytes) -> SplitData:
    _need(data, 18)
    return SplitData(
        seconds=_at(data, 0, 3) / 100,
        metres=_at(data, 3, 3) / 10,
        split_seconds=_at(data, 6, 3) / 10,
        split_metres=_at(data, 9, 3),
        rest_seconds=_at(data, 12, 2),
        rest_metres=_at(data, 14, 2),
        interval_type=data[16],
        number=data[17],
    )


def additional_split(data: bytes) -> AdditionalSplit:
    _need(data, 19)
    return AdditionalSplit(
        seconds=_at(data, 0, 3) / 100,
        strokes_per_minute=data[3],
        work_heart_rate=data[4],
        rest_heart_rate=data[5],
        pace_per_500m=_at(data, 6, 2) / 10,
        calories=_at(data, 8, 2),
        calories_per_hour=_at(data, 10, 2),
        metres_per_second=_at(data, 12, 2) / 1000,
        watts=_at(data, 14, 2),
        drag_factor=data[16],
        number=data[17],
        machine_type=data[18],
    )


def summary(data: bytes) -> Summary:
    _need(data, 20)
    return Summary(
        log_date=_at(data, 0, 2),
        log_time=_at(data, 2, 2),
        seconds=_at(data, 4, 3) / 100,
        metres=_at(data, 7, 3) / 10,
        strokes_per_minute=data[10],
        ending_heart_rate=data[11],
        average_heart_rate=data[12],
        lowest_heart_rate=data[13],
        highest_heart_rate=data[14],
        drag_factor=data[15],
        recovery_heart_rate=data[16],
        workout_type=data[17],
        pace_per_500m=_at(data, 18, 2) / 10,
    )


def additional_summary(data: bytes) -> AdditionalSummary:
    _need(data, 19)
    return AdditionalSummary(
        log_date=_at(data, 0, 2),
        log_time=_at(data, 2, 2),
        interval_type=data[4],
        split_size=_at(data, 5, 2),
        split_count=data[7],
        calories=_at(data, 8, 2),
        watts=_at(data, 10, 2),
        rest_metres=_at(data, 12, 3),
        rest_seconds=_at(data, 15, 2),
        calories_per_hour=_at(data, 17, 2),
    )


class ForceCurve:
    """Joins the notifications of characteristic 0x003D: one curve travels in several.

    The first byte holds the number of notifications of the curve and the number of points
    in this one, the second its place in the sequence [p. 23]. Whether that place starts at
    0 or 1 is not written: both work here."""

    def __init__(self) -> None:
        self._points: list[int] = []
        self._pieces = 0
        self._last: int | None = None

    def feed(self, data: bytes) -> list[int] | None:
        """Give it a notification, get the whole curve with the last one, else None."""
        _need(data, 2)
        pieces, words, place = data[0] >> 4, data[0] & 0x0F, data[1]
        _need(data, 2 + 2 * words)
        if self._last is None or place != self._last + 1:  # a new curve, or a piece was lost
            self._points, self._pieces = [], 0
            if place > 1:
                self._last = None
                return None
        self._last = place
        self._pieces += 1
        self._points += [_at(data, 2 + 2 * i, 2) for i in range(words)]
        if self._pieces < pieces:
            return None
        self._last = None
        return self._points


DECODERS: dict[int, Callable[[bytes], object]] = {
    0x0031: readings.general_status,
    0x0032: readings.additional_status_1,
    0x0033: readings.additional_status_2,
    0x0035: stroke,
    0x0036: readings.additional_stroke,
    0x0037: split_data,
    0x0038: additional_split,
    0x0039: summary,
    0x003A: additional_summary,
}
"""Short UUID to function. ``link.subscribe(bluetooth.uuid(0x0035), ...)`` gives the bytes."""
