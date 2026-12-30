"""Targets, free rest, watt-minutes, and the detailed readings.

The frames come from the samples of the official document, revision 0.31."""

import pytest

from pm5_csafe import (
    CaloriesPerHour,
    Fixed,
    Goal,
    Interval,
    Intervals,
    Monitor,
    Pace,
    State,
    Variable,
    Watts,
    encode,
    notifications,
)
from pm5_csafe.commands import Pm, split
from pm5_csafe.fake import FakeLink, FakePm5
from pm5_csafe.programs import Workout, route
from pm5_csafe.readings import IntervalType, WorkoutState
from pm5_csafe.workouts import WorkoutType, public


def frames(workout: Workout) -> list[str]:
    return [encode(contents).hex(" ").upper() for contents in route(workout).frames]


def program(pm: FakePm5, workout: Workout) -> Monitor:
    monitor = Monitor(FakeLink(pm), sleep=pm.wait)
    monitor.program(workout)
    return monitor


# ── workouts ──────────────────────────────────────────────────────────────────


def test_watt_minutes_by_splits_as_on_page_90() -> None:
    assert frames(Fixed(Goal.WATT_MINUTES, 1000, 200)) == [
        "F1 76 18 01 01 0B 03 05 C0 00 00 03 E8 05 05 C0 00 00 00 C8 14 01 01 13 02 01 01 45 F2"
    ]


def test_watt_minute_intervals_as_the_table_of_page_93() -> None:
    """The printed frame is wrong, the table beside it is right."""
    assert frames(Intervals(Interval(Goal.WATT_MINUTES, 250, 60)))[0].startswith(
        "F1 76 15 01 01 0D 03 05 C0 00 00 00 FA 04 02 00 3C 14 01 01 13 02 01 01"
    )


def test_target_pace_in_intervals_as_on_page_96() -> None:
    """Its checksum is printed C6: the right one is 09."""
    pace = Pace(100)
    workout = Variable(
        [
            Interval(Goal.DISTANCE, 500, 60, pace),
            Interval(Goal.TIME, 180, 0, pace),
            Interval(Goal.DISTANCE, 1000, 0, pace),
            Interval(Goal.TIME, 300, 120, pace),
        ]
    )
    assert frames(workout) == [
        "F1 76 6F 18 01 00 01 01 08 17 01 01 03 05 80 00 00 01 F4 04 02 00 3C 06 04 00 00 27 10 14 01 01 "
        "18 01 01 17 01 00 03 05 00 00 00 46 50 04 02 00 00 06 04 00 00 27 10 14 01 01 "
        "18 01 02 17 01 01 03 05 80 00 00 03 E8 04 02 00 00 06 04 00 00 27 10 14 01 01 "
        "18 01 03 17 01 00 03 05 00 00 00 75 30 04 02 00 78 06 04 00 00 27 10 14 01 01 13 02 01 01 09 F2"
    ]


def test_free_rest_as_on_page_97() -> None:
    pace = Pace(130)
    workout = Variable([Interval(Goal.DISTANCE, 100, None, pace), Interval(Goal.TIME, 120, None, pace)])
    assert frames(workout) == [
        "F1 76 45 18 01 00 01 01 08 17 01 04 03 05 80 00 00 00 64 04 02 00 00 06 04 00 00 32 C8 14 01 01 "
        "18 01 01 17 01 03 03 05 00 00 00 2E E0 04 02 00 00 06 04 00 00 32 C8 14 01 01 "
        "01 01 09 05 05 80 00 00 00 00 13 02 01 01 8F F2"
    ]


def test_a_repeated_interval_has_no_free_rest() -> None:
    with pytest.raises(ValueError, match="variable intervals"):
        Intervals(Interval(Goal.DISTANCE, 500, None))


@pytest.mark.parametrize(
    ("target", "command"),
    [(Pace(125.5), "06 04 00 00 31 06"), (Watts(200), "15 02 00 C8"), (CaloriesPerHour(900), "16 02 03 84")],
)
def test_a_target_takes_the_proprietary_route(target: Pace | Watts | CaloriesPerHour, command: str) -> None:
    way = route(Fixed(Goal.DISTANCE, 2000, target=target))
    assert not way.public
    assert command in frames(Fixed(Goal.DISTANCE, 2000, target=target))[0]
    assert command in frames(Intervals(Interval(Goal.TIME, 60, 60, target)))[0]


@pytest.mark.parametrize("target", [Pace(0), Pace(-1), Watts(0), Watts(70_000), CaloriesPerHour(-5)])
def test_a_wrong_target_never_leaves(target: Pace | Watts | CaloriesPerHour) -> None:
    with pytest.raises(ValueError):
        Fixed(Goal.TIME, 600, target=target)
    with pytest.raises(ValueError):
        Interval(Goal.TIME, 60, target=target)


def test_watt_minutes_have_no_public_route() -> None:
    with pytest.raises(ValueError, match="no watt-minutes"):
        public(Goal.WATT_MINUTES, 100)


@pytest.mark.parametrize(
    ("workout", "kind"),
    [
        (Fixed(Goal.WATT_MINUTES, 1000), WorkoutType.WATT_MINUTES),
        (Intervals(Interval(Goal.WATT_MINUTES, 250, 60)), WorkoutType.WATT_MINUTE_INTERVAL),
        (Variable([Interval(Goal.CALORIES, 20, None)] * 3), WorkoutType.VARIABLE_UNDEFINED_REST),
        (Fixed(Goal.TIME, 600, target=Watts(150)), WorkoutType.TIME),
    ],
)
def test_the_simulator_takes_them(workout: Workout, kind: WorkoutType) -> None:
    assert program(FakePm5(), workout).progress().workout_type == kind


def test_watt_minutes_are_counted() -> None:
    pm = FakePm5()
    monitor = Monitor(FakeLink(pm), sleep=pm.wait)
    monitor.program(Fixed(Goal.WATT_MINUTES, 200), in_use=True)
    pm.row(seconds=55, metres=220)  # 179 W: 164 watt-minutes
    assert pm.state is State.IN_USE
    pm.row(seconds=15, metres=60)
    assert pm.state is State.FINISHED


# ── detailed readings ─────────────────────────────────────────────────────────


def test_progress() -> None:
    pm = FakePm5()
    monitor = program(pm, Variable([Interval(Goal.DISTANCE, 500, 60)] * 2))
    before = monitor.progress()
    assert (before.workout_state, before.interval_type) == (WorkoutState.WAIT_TO_BEGIN, IntervalType.DISTANCE)
    assert (before.interval_count, before.rest) == (0, 0)
    pm.row(seconds=10, metres=40)
    after = monitor.progress()
    assert (after.workout_state, after.seconds, after.metres) == (WorkoutState.ROWING, 10.0, 460.0)


@pytest.mark.parametrize("points", [0, 1, 15, 16, 17, 40])
def test_the_force_curve_and_the_heartbeats_are_read_whole_and_once(points: int) -> None:
    pm = FakePm5()
    curve = [300 + i for i in range(points)]
    pm.force, pm.heartbeats = list(curve), list(curve)
    monitor = Monitor(FakeLink(pm))
    assert (monitor.force_curve(), monitor.heartbeats()) == (curve, curve)
    assert (monitor.force_curve(), monitor.heartbeats()) == ([], [])


def test_a_monitor_that_never_ends_its_curve_is_left() -> None:
    pm = FakePm5()
    pm.force = [1] * 10_000
    assert len(Monitor(FakeLink(pm)).force_curve()) == 320


def test_the_machine() -> None:
    pm = FakePm5()
    pm.battery_percent, pm.machine_type = 87, 128
    machine = Monitor(FakeLink(pm)).machine()
    assert (machine.battery_percent, machine.machine_type) == (87, 128)


def test_progress_asks_only_for_public_commands() -> None:
    from pm5_csafe.readings import PROGRESS

    ((_, inner),) = split(PROGRESS)
    assert [code for code, _ in split(inner)] == [0xA0, 0xA3, 0x89, 0x8D, 0x8E, 0x9F, 0xCF]
    assert Pm.GET_STROKE_STATE not in inner


# ── notifications ─────────────────────────────────────────────────────────────


def counting(size: int) -> bytes:
    """01 02 03...: every byte tells its place."""
    return bytes(range(1, size + 1))


def test_stroke() -> None:
    seen = notifications.stroke(bytes.fromhex("D43000 8813 00 8C 50 6400 E803 E803 F401 B80B 1400"))
    assert (seen.seconds, seen.metres, seen.drive_metres, seen.drive_seconds) == (125.0, 500.0, 1.4, 0.8)
    assert (seen.recovery_seconds, seen.stroke_metres) == (1.0, 10.0)
    assert (seen.peak_force_pounds, seen.average_force_pounds, seen.work_joules) == (100.0, 50.0, 300.0)
    assert seen.stroke_count == 20


def test_split() -> None:
    seen = notifications.split_data(bytes.fromhex("D43000 881300 E20400 F40100 3C00 0A00 01 02"))
    assert (seen.split_seconds, seen.split_metres) == (125.0, 500)
    assert (seen.rest_seconds, seen.rest_metres, seen.interval_type, seen.number) == (60, 10, 1, 2)


def test_additional_split() -> None:
    seen = notifications.additional_split(bytes.fromhex("D43000 18 8E 78 E204 2000 5203 A00F B300 78 02 05"))
    assert (seen.strokes_per_minute, seen.work_heart_rate, seen.rest_heart_rate) == (24, 142, 120)
    assert (seen.pace_per_500m, seen.calories, seen.calories_per_hour) == (125.0, 32, 850)
    assert (seen.metres_per_second, seen.watts) == (4.0, 179)
    assert (seen.drag_factor, seen.number, seen.machine_type) == (120, 2, 5)


def test_summary() -> None:
    seen = notifications.summary(bytes.fromhex("0102 0304 D43000 881300 18 8E 82 50 96 78 64 03 E204"))
    assert (seen.log_date, seen.log_time, seen.seconds, seen.metres) == (0x0201, 0x0403, 125.0, 500.0)
    assert (seen.ending_heart_rate, seen.average_heart_rate) == (142, 130)
    assert (seen.lowest_heart_rate, seen.highest_heart_rate, seen.recovery_heart_rate) == (80, 150, 100)
    assert (seen.drag_factor, seen.workout_type, seen.pace_per_500m) == (120, 3, 125.0)


def test_additional_summary() -> None:
    seen = notifications.additional_summary(bytes.fromhex("0102 0304 01 F401 04 2000 B300 0A0000 3C00 5203"))
    assert (seen.interval_type, seen.split_size, seen.split_count) == (1, 500, 4)
    assert (seen.calories, seen.watts, seen.rest_metres) == (32, 179, 10)
    assert (seen.rest_seconds, seen.calories_per_hour) == (60, 850)


@pytest.mark.parametrize(("short", "size"), [(0x35, 20), (0x37, 18), (0x38, 19), (0x39, 20), (0x3A, 19)])
def test_a_notification_cut_short_is_refused_and_a_longer_one_is_read(short: int, size: int) -> None:
    decode = notifications.DECODERS[short]
    assert decode(counting(size)) == decode(counting(size) + b"new")
    with pytest.raises(ValueError, match=f"{size} expected"):
        decode(counting(size - 1))


@pytest.mark.parametrize("first", [0, 1])
def test_a_force_curve_is_joined(first: int) -> None:
    curve = notifications.ForceCurve()
    pieces = [bytes((0x32, first + i, *(i, 0, i, 1))) for i in range(3)]
    for _ in range(2):  # one curve after another
        assert [curve.feed(piece) for piece in pieces] == [None, None, [0, 256, 1, 257, 2, 258]]


def test_a_force_curve_with_a_lost_piece_is_dropped_and_the_next_one_is_whole() -> None:
    curve = notifications.ForceCurve()
    pieces = [bytes((0x31, place, place, 0)) for place in range(3)]
    assert [curve.feed(pieces[i]) for i in (0, 2)] == [None, None]
    assert [curve.feed(piece) for piece in pieces] == [None, None, [0, 1, 2]]
