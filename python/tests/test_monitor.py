from typing import Any

import pytest

from pm5_csafe import Goal, Monitor, NotTaken, Refused
from pm5_csafe.fake import FakeLink, FakePm5, Quirks
from pm5_csafe.reply import State
from pm5_csafe.workouts import DisplayUnits, Interval, intervals, public, variable_intervals


class Recorder:
    def __init__(self, **settings: Any) -> None:
        self.pm = FakePm5(**settings)
        self.sent: list[str] = []
        self.slept: list[float] = []
        self.monitor = Monitor(FakeLink(self.pm, trace=self._note), sleep=self.slept.append)

    def _note(self, direction: str, data: bytes) -> None:
        if direction == ">":
            self.sent.append(data.hex(" ").upper())


def test_reset_ends_the_workout_first_and_ignores_that_verdict() -> None:
    erg = Recorder()
    assert erg.monitor.reset().state is State.READY
    assert erg.sent == ["F1 86 86 F2", "F1 81 81 F2"]


def test_reset_raises_when_reset_itself_is_refused() -> None:
    with pytest.raises(Refused, match="REJECTED in state READY"):
        Recorder(refuse={0x81}).monitor.reset()


def test_public_workout_ends_in_use_with_its_goal() -> None:
    erg = Recorder()
    status = erg.monitor.start_public(public(Goal.DISTANCE, 2000, 500))
    assert status.state is State.IN_USE
    assert erg.pm.goal == (Goal.DISTANCE, 2000)
    assert erg.pm.split == (Goal.DISTANCE, 500)


def test_a_refused_workout_carries_its_error() -> None:
    erg = Recorder(refuse={0x24}, error=65)
    with pytest.raises(Refused, match="error 65: the split") as caught:
        erg.monitor.start_public(public(Goal.DISTANCE, 2000))
    assert caught.value.error == 65
    assert "F1 85 85 F2" not in erg.sent


def test_insists_once_when_the_state_does_not_follow(monkeypatch: pytest.MonkeyPatch) -> None:
    erg = Recorder()
    original = erg.pm.process

    def stubborn(contents: bytes) -> bytes:
        reply = original(contents)
        if contents != b"\x85":
            return reply
        erg.pm.state = State.READY
        return bytes((reply[0] & 0xF0 | State.READY,))

    monkeypatch.setattr(erg.pm, "process", stubborn)
    assert erg.monitor.start_public(public(Goal.TIME, 1200)).state is State.IN_USE
    assert "F1 82 85 07 F2" in erg.sent


def test_intervals_leave_the_screen_a_second() -> None:
    erg = Recorder()
    erg.monitor.start(variable_intervals([Interval(Goal.DISTANCE, 500, 60)] * 10))
    assert len(erg.sent) == 2
    assert erg.slept == [1.0]


def test_units_and_terminate() -> None:
    erg = Recorder()
    erg.monitor.start(intervals(Interval(Goal.TIME, 60, 60)))
    erg.monitor.show(DisplayUnits.WATTS)
    assert erg.pm.screen == 32
    assert erg.pm.goal is not None
    erg.monitor.terminate()
    assert erg.pm.goal is None


def test_fine_distance_is_what_remains_on_a_goal() -> None:
    erg = Recorder()
    erg.monitor.start_public(public(Goal.DISTANCE, 500))
    assert erg.monitor.fine().metres == 500.0
    erg.pm.row(seconds=20, metres=73)
    fine = erg.monitor.fine()
    assert (fine.seconds, fine.metres) == (20.0, 427.0)


def test_a_monitor_offline_asks_for_the_menu_button() -> None:
    erg = Recorder()
    erg.pm.row(seconds=10, metres=40)
    with pytest.raises(Refused, match="press Menu"):
        erg.monitor.reset()


def test_measurements_and_identity() -> None:
    erg = Recorder()
    erg.pm.row(seconds=120, metres=500)
    measured = erg.monitor.measurements()
    assert (measured.seconds, measured.metres, measured.pace_per_500m) == (120, 500, 120.0)
    assert measured.watts == 203
    assert erg.monitor.status().state is State.OFFLINE
    identity = erg.monitor.identity()
    assert identity is not None
    assert (identity.model, identity.serial) == (5, "430000000")


def test_calories_accepted_but_ignored_are_not_a_success() -> None:
    """What firmware 39 does by the public route."""
    erg = Recorder(quirks=Quirks(ignores_public_calories=True))
    with pytest.raises(NotTaken, match=r"not taken.*workout type JUST_ROW"):
        erg.monitor.start_public(public(Goal.CALORIES, 50))
    assert sum(erg.slept) == pytest.approx(4.0)  # two tries of two seconds


def test_calories_taken_are_a_success() -> None:
    assert Recorder().monitor.start_public(public(Goal.CALORIES, 50)).state is State.IN_USE


def test_the_old_count_is_cured_by_a_second_try() -> None:
    erg = Recorder(quirks=Quirks(keeps_old_count=True))
    erg.monitor.start_public(public(Goal.DISTANCE, 500))
    erg.pm.row(seconds=20, metres=73)
    erg.monitor.start_public(public(Goal.DISTANCE, 1000))
    assert erg.monitor.fine().metres == 1000


def test_a_monitor_that_reads_nothing_back_is_named_as_such(monkeypatch: pytest.MonkeyPatch) -> None:
    erg = Recorder()
    monkeypatch.setattr(erg.pm, "_wrapped_read", lambda code, order: None)
    with pytest.raises(NotTaken, match="does not say"):
        erg.monitor.start_public(public(Goal.TIME, 60))
