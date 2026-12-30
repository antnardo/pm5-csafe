"""The simulator follows the document: these tests keep it honest."""

from typing import Any

import pytest

from pm5_csafe import readings
from pm5_csafe.commands import Cmd, Pm, Wrapper, long, wrap
from pm5_csafe.fake import FakeChain, FakeLink, FakePm5, Phase, Quirks, Refusal
from pm5_csafe.frame import decode, encode
from pm5_csafe.reply import Previous, State, parse_contents
from pm5_csafe.workouts import Goal, fixed, public


def ask(pm: FakePm5, text: str):
    return parse_contents(pm.process(bytes.fromhex(text)))


def test_bit_7_changes_when_accepted_stays_when_refused_and_is_1_after_reset() -> None:
    pm = FakePm5()
    toggles = [ask(pm, c).status.toggle for c in ("80", "80", "86", "21 03", "80", "81", "81")]
    assert toggles == [True, False, False, False, True, True, True]


def test_a_public_write_brings_the_wrapper_alone_and_a_proprietary_one_its_code() -> None:
    # Received from two real monitors, firmware 39 and 908.
    pm = FakePm5()
    assert pm.process(public(Goal.DISTANCE, 500, 500)) == bytes.fromhex("81 1A 00")
    assert pm.process(bytes.fromhex("21 03 F4 01 24 24 02 00 00 85")) == bytes.fromhex("05")
    assert pm.process(bytes.fromhex("76 04 13 02 01 1E")) == bytes.fromhex("85 76 01 13")


def test_a_refusal_keeps_what_was_answered_before_it_and_stops_there() -> None:
    # 500 m by 50 m, then GO_IN_USE: received from the same monitors.
    pm = FakePm5()
    frame = "21 03 F4 01 24 1A 07 05 05 80 32 00 00 00 24 02 00 00 85"
    assert pm.process(bytes.fromhex(frame)) == bytes.fromhex("11 1A 00")


def test_a_split_longer_than_the_goal_is_refused_and_the_error_kept() -> None:
    pm = FakePm5()
    split = wrap(Wrapper.PUBLIC, long(Pm.SET_SPLIT_DURATION, bytes.fromhex("80 F4 01 00 00")))
    goal = long(Cmd.SET_DISTANCE_GOAL, bytes.fromhex("C8 00 24"))
    assert (
        ask(pm, (goal + split + long(Cmd.SET_PROGRAM, bytes(2))).hex()).status.previous is Previous.REJECTED
    )
    error = ask(pm, wrap(Wrapper.PUBLIC, bytes((Pm.GET_ERROR_VALUE,))).hex())
    assert error.get(Pm.GET_ERROR_VALUE, Wrapper.PUBLIC) == bytes((65, 0))


@pytest.mark.parametrize(
    ("amount", "split", "accepted"),
    [(500, 100, True), (500, 50, False), (10_000, 100, True), (10_100, 100, False)],
)
def test_a_split_out_of_limits_is_refused(amount: int, split: int, accepted: bool) -> None:
    goal = long(Cmd.SET_DISTANCE_GOAL, amount.to_bytes(2, "little") + b"\x24")
    data = b"\x80" + split.to_bytes(4, "little")
    frame = goal + wrap(Wrapper.PUBLIC, long(Pm.SET_SPLIT_DURATION, data)) + long(Cmd.SET_PROGRAM, bytes(2))
    assert ask(FakePm5(), frame.hex()).status.accepted is accepted


def test_the_split_outlives_the_workout_and_the_reset() -> None:
    pm = FakePm5()
    ask(pm, public(Goal.DISTANCE, 2000, 500).hex())
    ask(pm, "81")
    assert ask(pm, "21 03 C8 00 24 24 02 00 00").status.previous is Previous.REJECTED
    assert ask(pm, public(Goal.DISTANCE, 200).hex()).status.accepted


def test_reset_is_refused_during_a_workout_and_finish_outside_one() -> None:
    pm = FakePm5()
    assert not ask(pm, "86").status.accepted
    ask(pm, "85")
    assert not ask(pm, "81").status.accepted
    assert ask(pm, "86").status.accepted
    assert ask(pm, "81").status.accepted


def test_go_idle_is_refused_during_a_workout() -> None:
    pm = FakePm5()
    ask(pm, "21 03 E8 03 24 24 02 00 00 85")
    reply = ask(pm, "82")
    assert not reply.status.accepted
    assert reply.status.state.name == "IN_USE"


def test_terminate_leaves_offline_without_menu() -> None:
    pm = FakePm5()
    pm.row(10, 40)
    assert not ask(pm, "81").status.accepted
    assert ask(pm, "76 04 13 02 01 02").status.accepted
    assert ask(pm, "81").status.accepted


def test_data_is_never_taken_for_a_command() -> None:
    pm = FakePm5()
    ask(pm, "21 03 85 00 24")  # 133 m: 85 is also GO_IN_USE
    assert pm.state is State.READY


def test_rowing_without_a_workout_goes_offline_until_menu() -> None:
    pm = FakePm5()
    pm.row(10, 40)
    assert ask(pm, "80").status.state is State.OFFLINE
    for command in ("81", "85", "21 03 F4 01 24 24 02 00 00"):
        assert not ask(pm, command).status.accepted
    pm.press_menu()
    assert ask(pm, "80").status.state is State.READY


@pytest.mark.parametrize("contents", ["21 03 D0", "1A 02 05 05"])
def test_a_command_cut_short_is_a_bad_frame(contents: str) -> None:
    assert ask(FakePm5(), contents).status.previous is Previous.BAD


# ── the rower and the time ────────────────────────────────────────────────────


def programmed(goal: Goal, amount: int, **settings: Any) -> FakePm5:
    pm = FakePm5(**settings)
    pm.process(public(goal, amount))
    assert ask(pm, "85").status.state is State.IN_USE
    return pm


def test_time_stands_still_until_it_is_moved() -> None:
    pm = programmed(Goal.DISTANCE, 2000)
    pm.start_rowing(speed=4.0)
    assert (pm.seconds, pm.metres) == (0, 0)
    pm.wait(100)
    assert (pm.seconds, pm.metres) == (100, 400)


def test_a_clock_moves_it_too() -> None:
    clock = [50.0]
    pm = programmed(Goal.DISTANCE, 2000, clock=lambda: clock[0])
    pm.start_rowing(speed=4.0)
    clock[0] += 10
    assert pm.metres == 40


def test_a_workout_from_the_first_stroke_to_ready() -> None:
    pm = programmed(Goal.DISTANCE, 2000)
    pm.wait(30)
    assert (pm.phase, pm.seconds) == (Phase.WAITING, 0)
    pm.start_rowing(speed=4.0)
    pm.wait(500.5)
    assert (pm.state, pm.phase, pm.metres) == (State.FINISHED, Phase.ENDED, 2000)
    pm.wait(1)
    assert (pm.phase, pm.seconds) == (Phase.LOGGED, pytest.approx(500))
    pm.stop_rowing()
    pm.wait(220)
    assert pm.state is State.READY


@pytest.mark.parametrize(("goal", "amount", "rowed"), [(Goal.TIME, 120, 120), (Goal.CALORIES, 100, 392.7)])
def test_other_goals_end_at_their_own_instant(goal: Goal, amount: int, rowed: float) -> None:
    pm = programmed(goal, amount)
    pm.start_rowing(speed=4.0)  # 179.2 W, 916.7 calories per hour
    pm.wait(rowed + 100)
    assert pm.state is State.FINISHED
    assert pm.seconds == pytest.approx(rowed, abs=0.05)


def test_one_jump_or_a_thousand_give_the_same_count() -> None:
    counts = []
    for step in (1200, 1):
        pm = programmed(Goal.DISTANCE, 5000)
        for at, speed in ((0, 4.1), (200, 3.7), (300, 0), (330, 4.4)):
            pm.start_rowing(speed, at=at)
        for _ in range(1200 // step):
            pm.wait(step)
        counts.append((pm.seconds, pm.session.calories, pm.state))
    assert counts[0] == pytest.approx(counts[1])
    assert counts[0][0] == pytest.approx(330 + 3810 / 4.4)


def test_the_pause_after_6_s_a_stroke_ends_it_and_220_s_end_the_workout() -> None:
    pm = programmed(Goal.DISTANCE, 2000)
    pm.row(seconds=10, metres=40)
    pm.wait(5.9)
    assert pm.state is State.IN_USE
    pm.wait(0.2)
    assert pm.state is State.PAUSED
    pm.row(seconds=10, metres=40)
    assert (pm.state, pm.metres) == (State.IN_USE, pytest.approx(80))
    pm.wait(6 + 220)
    assert (pm.state, pm.phase) == (State.FINISHED, Phase.TERMINATED)


def test_a_workout_never_begun_pauses_after_220_s() -> None:
    pm = programmed(Goal.DISTANCE, 2000)
    pm.wait(219)
    assert pm.state is State.IN_USE
    pm.wait(1)
    assert pm.state is State.PAUSED


def test_when_rowing_stops_the_screen_values_stay_and_the_fine_time_goes_on() -> None:
    pm = programmed(Goal.DISTANCE, 2000)
    pm.row(seconds=20, metres=80)
    during = pm.process(bytes.fromhex("A0 A6 A7 B4"))[1:]
    pm.wait(5)
    assert pm.process(bytes.fromhex("A0 A6 A7 B4"))[1:] == during
    assert during == bytes.fromhex("A0 03 00 00 14  A6 03 FA 00 39  A7 03 18 00 54  B4 03 B3 00 58")
    fine = readings.fine(ask(pm, readings.FINE.hex()))
    assert (fine.seconds, fine.metres) == (25.0, 1920.0)


def test_the_fine_time_counts_down_on_a_time_goal() -> None:
    pm = programmed(Goal.TIME, 120)
    assert pm.process(readings.FINE)[1:] == bytes.fromhex("1A 0E A0 05 E0 2E 00 00 00 A3 05 00 00 00 00 00")
    pm.start_rowing(speed=5.0)
    pm.wait(32.97)
    fine = readings.fine(ask(pm, readings.FINE.hex()))
    assert (fine.seconds, fine.metres) == (87.03, 164.8)


def test_nobody_identified_goes_back_to_idle_after_10_s() -> None:
    pm = FakePm5()
    ask(pm, "83")
    pm.wait(9)
    assert pm.state is State.HAVE_ID
    pm.wait(1)
    assert pm.state is State.IDLE
    pm.start_rowing()
    assert pm.state is State.MANUAL


def test_a_link_lost_while_rowing_leaves_the_workout_going_and_the_monitor_offline() -> None:
    pm = programmed(Goal.DISTANCE, 2000)
    pm.start_rowing(speed=4.0)
    pm.wait(10)
    pm.cut_link()
    pm.wait(10)
    assert (pm.state, pm.metres) == (State.OFFLINE, 80)
    assert not ask(pm, "81").status.accepted


# ── refusals and quirks ───────────────────────────────────────────────────────


def test_the_error_register_keeps_the_first_error_even_once_read() -> None:
    pm = FakePm5()
    for refused in ("20 03 00 00 05 24 02 00 00", "21 03 F4 01 24 1A 07 05 05 80 32 00 00 00 24 02 00 00"):
        assert not ask(pm, refused).status.accepted
        for _ in range(2):
            assert readings.error_value(ask(pm, readings.ERROR_VALUE.hex())) == 64


def test_a_split_sent_before_a_goal_of_another_kind_is_not_taken() -> None:
    split, goal = "1A 07 05 05 00 E0 2E 00 00", "20 03 00 02 00"
    pm = programmed(Goal.DISTANCE, 500)
    ask(pm, "86")
    ask(pm, "81")
    assert ask(pm, split).status.accepted
    assert not ask(pm, f"{goal} 24 02 00 00").status.accepted
    assert ask(pm, f"{goal} {split} 24 02 00 00").status.accepted


def test_a_remembered_split_refuses_calories_and_shorter_goals() -> None:
    pm = FakePm5(quirks=Quirks(remembered_split=500))
    assert not ask(pm, "21 03 C8 00 24 24 02 00 00").status.accepted
    assert not ask(pm, public(Goal.CALORIES, 1000).hex()).status.accepted


def test_the_old_count_lasts_one_goal() -> None:
    pm = programmed(Goal.DISTANCE, 2000, quirks=Quirks(keeps_old_count=True))
    pm.row(seconds=20, metres=73)
    left = []
    for _ in range(2):
        for contents in ("86", "81", public(Goal.DISTANCE, 500).hex()):
            ask(pm, contents)
        left.append(readings.fine(ask(pm, readings.FINE.hex())).metres)
    assert left == [427, 500]


def test_the_other_quirks() -> None:
    assert not ask(FakePm5(quirks=Quirks(rowing_already=True)), "81").status.accepted
    late = FakePm5(quirks=Quirks(late_start=True))
    assert ask(late, "21 03 F4 01 24 24 02 00 00 85").status.state is State.READY
    assert ask(late, "85").status.state is State.IN_USE
    unknown_units = "76 04 13 02 01 63"
    assert ask(FakePm5(), unknown_units).status.accepted
    assert not ask(FakePm5(quirks=Quirks(strict_screen=True)), unknown_units).status.accepted
    unlicensed = FakePm5(quirks=Quirks(refuses_proprietary_workouts=True))
    (frame,) = fixed(Goal.DISTANCE, 2000)
    assert not ask(unlicensed, frame.hex()).status.accepted
    assert unlicensed.error == 128
    assert ask(unlicensed, unknown_units).status.accepted


def test_a_proprietary_workout_starts_with_the_first_stroke() -> None:
    pm = FakePm5()
    for frame in fixed(Goal.DISTANCE, 2000):
        assert ask(pm, frame.hex()).status.accepted
    pm.row(seconds=10, metres=40)
    assert (pm.state, pm.goal) == (State.OFFLINE, (Goal.DISTANCE, 2000))  # [real]
    assert pm.metres == pytest.approx(40)
    assert ask(pm, "1A 01 89").get(0x89, 0x1A) == b"\x03"  # its type stays [real]


# ── extending it ──────────────────────────────────────────────────────────────


class Shy(FakePm5):
    """Knows two more commands, and says nothing when asked to."""

    def proprietary_read(self, code: int, now: float) -> bytes | None:
        return bytes((int(now),)) if code == 0xF0 else super().proprietary_read(code, now)

    def proprietary_write(self, code: int, data: bytes, now: float) -> bytes | None:
        if code != 0x4F:
            return super().proprietary_write(code, data, now)
        if data == b"\0":
            raise Refusal(129)
        self.session.state_follows = False
        return data

    def process(self, contents: bytes) -> bytes:
        reply = super().process(contents)
        return b"" if contents == b"\x80" else reply


def test_a_subclass_adds_commands_refuses_keeps_silent_and_drives_the_session() -> None:
    pm = Shy()
    pm.wait(7)
    assert pm.process(bytes.fromhex("7E 01 F0")) == bytes.fromhex("81 7E 03 F0 01 07")
    assert pm.process(bytes.fromhex("76 03 4F 01 00")) == b"\x91"
    assert pm.error == 129
    assert pm.process(bytes.fromhex("76 03 4F 01 05"))[1:] == bytes.fromhex("76 03 4F 01 05")
    pm.start_rowing(speed=4.0)
    pm.wait(10)
    assert (pm.state, pm.metres) == (State.READY, 40)
    pm.state = State.HAVE_ID
    pm.wait(60)
    assert pm.state is State.HAVE_ID
    assert FakeChain(pm).answer(encode(b"\x80")) == []


# ── the cable ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("damaged", "number"),
    [
        ("F1 81 80 F2", 161),
        ("F1 F3 04 F3 04 F2", 160),
        ("F1 F2", 384),
        ("F0 FE 00 80 80 F2", 123),
        ("F1" + "00" * 119 + "F2", 166),
    ],
)
def test_a_damaged_frame_is_dropped_without_a_word_and_the_next_one_passes(damaged: str, number: int) -> None:
    pm = FakePm5()
    chain = FakeChain(pm)
    assert chain.answer(bytes.fromhex(damaged)) == []
    assert (pm.frames, pm.shown_error) == (0, number)
    assert chain.answer(encode(b"\x80")) == [bytes.fromhex("F1 81 81 F2")]


def test_addresses_reach_one_monitor_all_of_them_or_none() -> None:
    first, second = FakePm5("430000001"), FakePm5("430000002")
    chain = FakeChain(first, second)

    def serials(frame: bytes) -> list[bytes | None]:
        return [parse_contents(decode(r).contents).get(Cmd.GET_SERIAL) for r in chain.answer(frame)]

    serial = bytes((Cmd.GET_SERIAL,))
    assert serials(encode(serial)) == [b"430000001"]
    assert serials(encode(serial, 0xFD)) == [b"430000001", b"430000002"]
    second.address = 7
    assert serials(encode(serial, 7)) == [b"430000002"]
    assert chain.answer(bytes.fromhex("F0 07 00 80 80 F2")) == [bytes.fromhex("F0 00 07 81 81 F2")]
    assert serials(encode(serial, 8)) == []
    assert chain.answer(encode(b"\x82", 0xFF)) == []
    assert (first.state, second.state) == (State.IDLE, State.IDLE)


def test_a_reply_longer_than_its_report_goes_on_in_the_next() -> None:
    question = encode(bytes.fromhex("91 94 A0 A1 B4 A6"))
    reports = FakeChain(FakePm5()).receive(b"\x01" + question.ljust(20, b"\0"))
    assert [(r[0], len(r)) for r in reports] == [(1, 21)] * 3
    (whole,) = FakeChain(FakePm5()).receive(b"\x02" + question.ljust(120, b"\0"))
    assert b"".join(r[1:] for r in reports).rstrip(b"\0") == whole[1:].rstrip(b"\0")


def test_a_reply_too_long_for_a_frame_loses_its_last_answers_whole() -> None:
    link = FakeLink()
    assert [item.data for item in link.exchange(b"\x94" * 12).items] == [b"430000000"] * 10
