"""The simulator follows the document: these tests keep it honest."""

import pytest

from pm5_csafe.commands import Cmd, Pm, Wrapper, long, wrap
from pm5_csafe.fake import FakePm5
from pm5_csafe.reply import Previous, State, parse_contents
from pm5_csafe.workouts import Goal, public


def ask(pm: FakePm5, text: str):
    return parse_contents(pm.process(bytes.fromhex(text)))


def test_bit_7_changes_when_accepted_stays_when_refused_and_is_1_after_reset() -> None:
    pm = FakePm5()
    toggles = [ask(pm, c).status.toggle for c in ("80", "80", "86", "21 03", "80", "81", "81")]
    assert toggles == [True, False, False, False, True, True, True]


def test_writes_are_acknowledged_by_their_code_alone() -> None:
    assert FakePm5().process(public(Goal.DISTANCE, 2000, 500)) == bytes.fromhex("81 21 1A 01 05 24")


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
    ("amount", "split", "accepted"), [(500, 100, True), (500, 50, False), (10_000, 100, False)]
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
