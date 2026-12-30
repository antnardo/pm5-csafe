"""``Monitor.program``: any workout, over any link, and never a false success."""

from typing import Any

import pytest

from pm5_csafe import (
    Fixed,
    Goal,
    Interval,
    Intervals,
    JustRow,
    Locked,
    Monitor,
    NotTaken,
    Programmed,
    Refused,
    State,
    Stored,
    Variable,
)
from pm5_csafe.bluetooth import BluetoothLink
from pm5_csafe.fake import FakeHid, FakeLink, FakePm5, FakeRadio, Quirks
from pm5_csafe.link import LinkBase
from pm5_csafe.programs import Workout, route
from pm5_csafe.usb import UsbLink
from pm5_csafe.workouts import WorkoutType

REPEATED = Interval(Goal.DISTANCE, 500, 30)
WORKOUTS: list[tuple[Workout, bool, bool, WorkoutType]] = [
    (Fixed(Goal.DISTANCE, 2000, 500), True, True, WorkoutType.DISTANCE),
    (Fixed(Goal.TIME, 1200), True, True, WorkoutType.TIME),
    (Fixed(Goal.DISTANCE, 60_000), False, True, WorkoutType.DISTANCE),
    (Fixed(Goal.CALORIES, 100), False, False, WorkoutType.CALORIES),
    (JustRow(), False, False, WorkoutType.JUST_ROW),
    (Intervals(REPEATED), False, False, WorkoutType.DISTANCE_INTERVAL),
    (Intervals(Interval(Goal.TIME, 60, 60)), False, False, WorkoutType.TIME_INTERVAL),
    (Intervals(Interval(Goal.CALORIES, 20, 60)), False, False, WorkoutType.CALORIE_INTERVAL),
    (Variable([REPEATED] * 12), False, False, WorkoutType.VARIABLE_INTERVAL),
    (Stored(3), True, False, WorkoutType.DISTANCE),
]


def links(way: str, pm: FakePm5) -> LinkBase:
    if way == "direct":
        return FakeLink(pm)
    if way == "usb":
        return UsbLink(hid=FakeHid(pm))
    return BluetoothLink(pm.serial, connect=FakeRadio(pm).connect, gap=0.0)


def program(pm: FakePm5, workout: Workout, **options: Any) -> Programmed:
    return Monitor(FakeLink(pm), sleep=pm.wait).program(workout, **options)


@pytest.mark.parametrize(("workout", "public", "exact", "kind"), WORKOUTS)
@pytest.mark.parametrize("way", ["direct", "usb", "bluetooth"])
def test_every_workout_is_taken_and_read_back(
    way: str, workout: Workout, public: bool, exact: bool, kind: WorkoutType
) -> None:
    pm = FakePm5()
    with links(way, pm) as link:
        done = Monitor(link, sleep=pm.wait).program(workout)
    assert (done.public, done.exact, done.workout_type) == (public, exact, kind)
    assert pm.state is (State.IN_USE if public else State.READY)


@pytest.mark.parametrize("workout", [w for w, public, *_ in WORKOUTS if not public])
def test_a_locked_monitor_says_so_and_points_to_bluetooth(workout: Workout) -> None:
    pm = FakePm5(quirks=Quirks(refuses_proprietary_workouts=True))
    with pytest.raises(Locked, match=r"authorised program \(error 128\); over Bluetooth"):
        program(pm, workout)


def test_what_is_public_passes_on_a_locked_monitor() -> None:
    for workout in (w for w, public, *_ in WORKOUTS if public):
        assert program(FakePm5(quirks=Quirks(refuses_proprietary_workouts=True)), workout).public


def test_an_older_error_is_not_given_as_the_reason() -> None:
    pm = FakePm5(quirks=Quirks(refuses_proprietary_workouts=True), error=65)
    with pytest.raises(Refused, match="older error") as caught:
        program(pm, Intervals(REPEATED))
    assert not isinstance(caught.value, Locked)
    assert caught.value.older


def test_calories_do_not_take_the_public_route_that_ignores_them() -> None:
    pm = FakePm5(quirks=Quirks(ignores_public_calories=True))
    assert program(pm, Fixed(Goal.CALORIES, 50)).workout_type == WorkoutType.CALORIES


def test_it_leaves_a_free_row_and_drops_its_metres() -> None:
    pm = FakePm5()
    pm.row(seconds=10, metres=40)
    assert pm.state is State.OFFLINE
    program(pm, Fixed(Goal.DISTANCE, 500))
    assert (pm.state, pm.metres) == (State.IN_USE, 0)


def test_the_old_count_is_cured_by_a_second_try() -> None:
    pm = FakePm5(quirks=Quirks(keeps_old_count=True))
    program(pm, Fixed(Goal.DISTANCE, 500))
    pm.row(seconds=20, metres=73)
    program(pm, Fixed(Goal.DISTANCE, 1000))
    assert pm.metres == 0


def test_a_proprietary_workout_can_be_put_in_use() -> None:
    pm = FakePm5()
    assert program(pm, Fixed(Goal.CALORIES, 50), in_use=True).status.state is State.IN_USE
    assert pm.workout_type == WorkoutType.CALORIES


def test_a_workout_lost_by_go_in_use_is_seen() -> None:
    class Forgetful(FakePm5):
        def change_state(self, command: Any, now: float) -> None:
            super().change_state(command, now)
            if command == 0x85:
                self.workout_type = WorkoutType.JUST_ROW

    with pytest.raises(NotTaken):
        program(Forgetful(), Fixed(Goal.CALORIES, 50), in_use=True)


def test_a_state_that_does_not_follow_is_an_error() -> None:
    class Stubborn(FakePm5):
        def change_state(self, command: Any, now: float) -> None:
            if command != 0x85:
                super().change_state(command, now)

    with pytest.raises(Refused, match="accepted, but the monitor stays in state IDLE"):
        program(Stubborn(), Fixed(Goal.TIME, 60))


def test_an_empty_slot_is_refused() -> None:
    pm = FakePm5()
    del pm.stored[10]
    with pytest.raises(Refused, match="error 381: wrong workout number"):
        program(pm, Stored(10))


@pytest.mark.parametrize(
    "wrong",
    [
        lambda: Fixed(Goal.DISTANCE, 99),
        lambda: Fixed(Goal.TIME, 600, 19),
        lambda: Variable([]),
        lambda: Variable([REPEATED] * 51),
        lambda: Stored(0),
        lambda: Stored(11),
    ],
)
def test_a_wrong_workout_never_reaches_the_monitor(wrong: Any) -> None:
    with pytest.raises(ValueError):
        wrong()


def test_a_long_variable_workout_takes_several_frames() -> None:
    assert len(route(Variable([REPEATED] * 12)).frames) > 1


# ── each time the link opens ──────────────────────────────────────────────────


@pytest.mark.parametrize("way", ["direct", "usb", "bluetooth"])
def test_on_open_runs_at_each_opening_before_anyone_else(way: str) -> None:
    pm = FakePm5()
    link, seen = links(way, pm), []
    link.on_open = lambda opened: seen.append(Monitor(opened).identity())  # type: ignore[arg-type]
    for expected in (1, 2):
        with link:
            assert len(seen) == expected
    assert seen[0] is not None
    assert seen[0].serial == pm.serial


@pytest.mark.parametrize("way", ["usb", "bluetooth"])
def test_an_opening_that_fails_leaves_the_link_closed(way: str) -> None:
    link = links(way, FakePm5())

    def refuse(_: object) -> None:
        raise PermissionError("not this one")

    link.on_open = refuse
    with pytest.raises(PermissionError):
        link.open()
    with pytest.raises(RuntimeError, match="not open"):
        link.exchange(b"\x80")  # type: ignore[attr-defined]
