"""The simulated monitor where a program goes off the usual path."""

import pytest

from pm5_csafe import Fixed, Goal, Monitor, State, fake, readings
from pm5_csafe.bluetooth import BluetoothLink
from pm5_csafe.fake import FakeHid, FakeLink, FakePm5, FakeRadio, Quirks, Rower, Session
from pm5_csafe.link import Link
from pm5_csafe.monitor import Refused
from pm5_csafe.usb import UsbLink
from pm5_csafe.workouts import fixed, public

UNITS, PREPARE, TERMINATE = "76 04 13 02 01 1E", "76 04 13 02 01 01", "76 04 13 02 01 02"
SPLIT = "1A 07 05 05 80 F4 01 00 00"


class Mute(FakePm5):
    def process(self, contents: bytes) -> bytes:
        return b""


@pytest.mark.parametrize("way", ["direct", "usb", "bluetooth"])
def test_a_silent_monitor_ends_in_a_timeout_on_every_link(way: str) -> None:
    pm = Mute()
    link: Link
    if way == "direct":
        link = FakeLink(pm)
    elif way == "usb":
        link = UsbLink(hid=FakeHid(pm), timeout=0.05)
    else:
        link = BluetoothLink(pm.serial, connect=FakeRadio(pm).connect, timeout=0.05)
    link.open()
    try:
        with pytest.raises(TimeoutError):
            link.exchange(b"\x80")
    finally:
        link.close()


def test_the_direct_link_too_needs_a_monitor_that_accepts_standard_frames() -> None:
    pm = FakePm5()
    pm.accepts_standard_frames = False
    with pytest.raises(TimeoutError):
        FakeLink(pm).exchange(b"\x80")


# ── from one workout to the next ──────────────────────────────────────────────


def program_once(pm: FakePm5, contents: bytes) -> None:
    """Without the second try of ``Monitor.start_public``, which hides an old count."""
    for frame in (b"\x86", b"\x81", contents, b"\x85"):
        pm.process(frame)


def test_an_old_count_goes_on_with_the_new_goal_and_only_once() -> None:
    pm = FakePm5(quirks=Quirks(keeps_old_count=True))
    monitor = Monitor(FakeLink(pm))
    program_once(pm, public(Goal.DISTANCE, 500))
    pm.row(seconds=100, metres=500)
    assert pm.state is State.FINISHED

    program_once(pm, public(Goal.DISTANCE, 1000))
    assert (pm.state, pm.metres) == (State.IN_USE, 500)
    pm.row(seconds=20, metres=100)
    assert (pm.metres, monitor.fine().metres) == (pytest.approx(600), 400)

    program_once(pm, public(Goal.DISTANCE, 1000))
    assert (pm.metres, pm.seconds) == (0, 0)
    pm.row(seconds=20, metres=100)
    assert pm.metres == pytest.approx(100)


def test_a_finished_workout_leaves_nothing_ready_to_row() -> None:
    pm = FakePm5()
    Monitor(FakeLink(pm)).start_public(public(Goal.DISTANCE, 500))
    pm.row(seconds=100, metres=500)
    pm.wait(220)
    assert pm.state is State.READY
    pm.row(seconds=10, metres=40)
    assert (pm.state, pm.metres) == (State.OFFLINE, pytest.approx(40))


def test_a_second_proprietary_workout_follows_the_first() -> None:
    pm = FakePm5()
    monitor = Monitor(FakeLink(pm), sleep=pm.wait)
    for metres in (500, 600):
        monitor.clear()
        monitor.start(fixed(Goal.DISTANCE, metres))
        pm.row(seconds=10, metres=40)
        assert (pm.state, pm.metres) == (State.OFFLINE, pytest.approx(40))
        pm.row(seconds=200, metres=800)
        assert (pm.state, pm.metres) == (State.OFFLINE, metres)  # it never says FINISHED [real]


def test_put_in_use_a_proprietary_workout_says_finished() -> None:
    pm = FakePm5()
    Monitor(FakeLink(pm), sleep=pm.wait).program(Fixed(Goal.CALORIES, 5), in_use=True)
    pm.row(seconds=60, metres=240)
    assert pm.state is State.FINISHED


# ── OFFLINE ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("order", [SPLIT, UNITS, PREPARE, fixed(Goal.DISTANCE, 500)[0].hex()])
def test_offline_refuses_wrapped_orders_too_and_loses_nothing(order: str) -> None:
    pm = FakePm5()
    pm.row(seconds=10, metres=40)
    assert not Monitor(FakeLink(pm))._link.exchange(bytes.fromhex(order)).status.accepted
    assert (pm.state, pm.metres, pm.goal, pm.split, pm.screen) == (State.OFFLINE, 40, None, None, None)


def test_offline_answers_wrapped_reads_and_obeys_terminate() -> None:
    pm = FakePm5()
    monitor = Monitor(FakeLink(pm))
    pm.row(seconds=10, metres=40)
    assert monitor.fine() == readings.Fine(10.0, 40.0)
    monitor.terminate()
    assert pm.state is State.READY


def test_a_refusal_while_offline_names_both_ways_out() -> None:
    with pytest.raises(Refused, match=r"Menu.*terminate\(\)"):
        Monitor(FakeLink(FakePm5(quirks=Quirks(rowing_already=True)))).reset()


# ── mistakes in the calling program ───────────────────────────────────────────


@pytest.mark.parametrize(
    "name",
    ["seconds", "metres", "calories", "watts", "pace_per_500m", "strokes_per_minute", "goal", "phase"],
)
def test_what_follows_from_rowing_can_be_read_but_not_set(name: str) -> None:
    pm = FakePm5()
    getattr(pm, name)
    with pytest.raises(AttributeError):
        setattr(pm, name, 1)


def test_the_readings_of_the_object_are_those_of_the_cable() -> None:
    pm = FakePm5()
    pm.row(seconds=125, metres=500)
    seen = Monitor(FakeLink(pm)).measurements()
    assert (pm.pace_per_500m, pm.strokes_per_minute) == (125, 24)
    assert (seen.pace_per_500m, seen.strokes_per_minute) == (125, 24)
    assert (seen.watts, seen.calories) == (round(pm.watts), int(pm.calories)) == (179, 31)


def test_a_bug_in_a_subclass_is_not_taken_for_a_bad_frame() -> None:
    class Broken(FakePm5):
        def proprietary_read(self, code: int, now: float) -> bytes | None:
            raise ValueError("my bug")

    with pytest.raises(ValueError, match="my bug"):
        Broken().process(bytes.fromhex("7E 01 F0"))


@pytest.mark.parametrize("cut", ["81 24 02 00", "81 76 02 13 02", "1A 07 05 05 80 F4"])
def test_a_command_cut_short_is_bad_and_nothing_of_the_frame_is_done(cut: str) -> None:
    pm = FakePm5()
    pm.state = State.IDLE
    assert pm.process(bytes.fromhex(cut)) == b"\x22"


@pytest.mark.parametrize("seconds", [0, -1])
def test_rowing_takes_some_time(seconds: float) -> None:
    with pytest.raises(ValueError, match="seconds"):
        FakePm5().row(seconds, 100)


def test_the_error_numbers_keep_their_names() -> None:
    assert (fake.DURATION_ERROR, fake.SPLIT_ERROR) == (64, 65)


# ── the session ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("speed", [3.3, 5.1, 9.7])
def test_a_workout_ends_whatever_the_origin_of_the_clock(speed: float) -> None:
    # The larger the clock, the longer its smallest step: 0.2 ms here.
    class Counted(Session):
        steps = 0

        def next_event(self, now: float, until: float) -> float:
            self.steps += 1
            assert self.steps < 1000, "no end"
            return super().next_event(now, until)

    for origin in range(200):
        start = 1.8e12 + origin * 1.37
        session = Counted(Rower([(start, speed, 24)]), State.IN_USE, goal=(Goal.DISTANCE, 100))
        session.advance(start)
        session.advance(start + 60)
        assert (session.state, session.metres) == (State.FINISHED, 100)


def test_a_session_of_ones_own_decides_what_counts_and_how_fast() -> None:
    class Tired(Session):
        """The clock halves when nobody rows, and nothing counts before the 10th second."""

        def counts(self, now: float) -> bool:
            return now >= 10 and super().counts(now)

        def next_event(self, now: float, until: float) -> float:
            following = super().next_event(now, until)
            return min(following, 10) if now < 10 else following

        def rates(self, speed: float) -> dict[Goal, float]:
            rates = super().rates(speed)
            return rates if speed else rates | {Goal.TIME: 0.5}

    pm = FakePm5(session=Tired())
    monitor = Monitor(FakeLink(pm))
    monitor.start_public(public(Goal.DISTANCE, 2000))
    pm.row(seconds=15, metres=60)
    assert (pm.seconds, pm.metres) == (5, 20)
    pm.wait(4)
    assert pm.seconds == 7
