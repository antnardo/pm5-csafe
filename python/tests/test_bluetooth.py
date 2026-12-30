from collections.abc import Iterator
from contextlib import contextmanager

import pytest

from pm5_csafe.bluetooth import GENERAL_STATUS, BluetoothLink, name_matches
from pm5_csafe.fake import FakeRadio, Fault
from pm5_csafe.workouts import Goal, fixed

FINISH, RESET, STATUS, DISTANCE = b"\x86", b"\x81", b"\x80", b"\xa1"


@contextmanager
def connected(radio: FakeRadio, notifications: bool = True) -> Iterator[BluetoothLink]:
    link = BluetoothLink("430000000", timeout=0.15, notifications=notifications, connect=radio.connect)
    with link:
        yield link


@pytest.mark.parametrize("name", ["PM5 430000000", "PM5 430000000 Row", "PM5 430000000 Ski"])
@pytest.mark.parametrize("wanted", ["430000000", "PM5 430000000"])
def test_name_matches_the_three_forms(name: str, wanted: str) -> None:
    assert name_matches(name, wanted)


@pytest.mark.parametrize("name", [None, "", "PM5 4300000001", "PM5 43", "Polar H10"])
def test_name_does_not_match_a_neighbour(name: str | None) -> None:
    assert not name_matches(name, "430000000")


def test_an_empty_name_is_refused() -> None:
    with pytest.raises(ValueError, match="neighbour"):
        BluetoothLink(" ")


def test_subscribes_before_writing() -> None:
    radio = FakeRadio()
    with connected(radio) as link:
        link.exchange(STATUS)
    assert [name for name, _ in radio.operations] == ["subscribe", "write"]


def test_a_long_frame_leaves_in_pieces_of_20_bytes() -> None:
    radio = FakeRadio()
    with connected(radio) as link:
        link.exchange(fixed(Goal.DISTANCE, 2000, 400)[0])
    assert [len(data) for name, data in radio.operations if name == "write"] == [20, 9]
    assert radio.pm.goal == (Goal.DISTANCE, 2000)


@pytest.mark.parametrize("notifications", [True, False])
def test_a_long_reply_is_joined(notifications: bool) -> None:
    with connected(FakeRadio(), notifications) as link:
        reply = link.exchange(bytes.fromhex("91 94 A0 A1 A3"))
        assert reply.get(0x94) == b"430000000"
        assert reply.get(0xA3) == b"\0\0"


@pytest.mark.parametrize("notifications", [True, False])
def test_reset_is_not_judged_on_the_refusal_before_it(notifications: bool) -> None:
    radio = FakeRadio(faults={1: Fault(delay=0.06)})
    with connected(radio, notifications) as link:
        assert not link.exchange(FINISH).status.accepted
        assert link.exchange(RESET).status.accepted


def test_the_value_left_by_an_earlier_program_is_not_an_answer() -> None:
    radio = FakeRadio(value=bytes.fromhex("F1 91 91 F2"), faults={0: Fault(delay=0.05)})
    radio.pm.toggle = True
    with connected(radio, notifications=False) as link:
        assert link.exchange(RESET).status.accepted


@pytest.mark.parametrize(
    "fault",
    [
        Fault(reply_lost=True),
        Fault(frame_lost=True),
        Fault(delay=0.2),
        Fault(corrupted=1),
        Fault(piece_lost=0),
    ],
    ids=["reply lost", "frame lost", "late", "corrupted", "piece lost"],
)
def test_after_a_silence_the_next_replies_are_the_right_ones(fault: Fault) -> None:
    with connected(FakeRadio(faults={1: fault})) as link:
        link.exchange(STATUS)
        with pytest.raises(TimeoutError):
            link.exchange(RESET)
        assert not link.exchange(FINISH).status.accepted
        assert link.exchange(RESET).status.accepted
        assert link.exchange(DISTANCE).get(0xA1) == b"\0\0\x24"
        assert link.probes == 1


def test_a_reply_received_twice_counts_once() -> None:
    with connected(FakeRadio(faults={0: Fault(duplicated=True), 1: Fault(delay=0.06)})) as link:
        assert link.exchange(STATUS).status.accepted
        assert link.exchange(DISTANCE).get(0xA1) == b"\0\0\x24"
        assert link.discarded == 1


def test_every_refusal_is_received_although_bit_7_does_not_move() -> None:
    with connected(FakeRadio()) as link:
        link.exchange(STATUS)
        for _ in range(3):
            assert not link.exchange(FINISH).status.accepted
        assert link.exchange(RESET).status.accepted
        assert link.discarded == 0


def test_a_lost_connection_is_not_a_timeout() -> None:
    with connected(FakeRadio(faults={0: Fault(disconnects=True)})) as link:
        with pytest.raises(ConnectionError):
            link.exchange(STATUS)
        with pytest.raises(ConnectionError):
            link.exchange(STATUS)


def test_the_link_can_be_opened_again() -> None:
    link = BluetoothLink("430000000", connect=FakeRadio().connect)
    for _ in range(2):
        with link:
            assert link.exchange(STATUS).status.accepted
    link.close()  # once more does no harm
    with pytest.raises(RuntimeError, match="not open"):
        link.exchange(STATUS)


def test_a_monitor_out_of_reach_is_an_error() -> None:
    with pytest.raises(RuntimeError, match="no PM5"):
        BluetoothLink("431", connect=FakeRadio().connect).open()


def test_subscribe_and_sample_rate() -> None:
    radio = FakeRadio()
    with connected(radio) as link:
        link.subscribe(GENERAL_STATUS, print)
        link.set_sample_rate(3)
        with pytest.raises(ValueError, match="0 to 3"):
            link.set_sample_rate(4)
    assert ("subscribe", GENERAL_STATUS.encode()) in radio.operations


def test_a_command_the_monitor_does_not_know_is_answered_by_a_lone_status() -> None:
    with connected(FakeRadio()) as link:
        with pytest.raises(TimeoutError):
            link.exchange(b"\xaa")  # the first frame: the status could be an older one
        link.exchange(STATUS)
        assert link.exchange(b"\xaa").items == ()


def test_a_wrong_frame_leaves_as_it_is_and_the_next_exchange_finds_its_bearings() -> None:
    radio = FakeRadio()
    with connected(radio) as link:
        link.send_raw(bytes.fromhex("F1 81 00 F2"))
        assert link.exchange(STATUS).status.accepted
        assert link.probes == 1
    assert ("write", bytes.fromhex("F1 81 00 F2")) in radio.operations


def test_bluetooth_switched_off_is_a_lost_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    bleak = pytest.importorskip("bleak")

    async def off(*_: object, **__: object) -> None:
        raise bleak.exc.BleakError("Bluetooth device is turned off")

    monkeypatch.setattr(bleak.BleakScanner, "find_device_by_filter", off)
    with pytest.raises(ConnectionError, match="is it on and allowed"):
        BluetoothLink("430000000").open()
