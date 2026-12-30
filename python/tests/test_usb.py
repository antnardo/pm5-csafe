import pytest

from pm5_csafe.fake import FakeHid, FakePm5
from pm5_csafe.frame import FrameError, encode
from pm5_csafe.usb import UsbLink, find

RESET = b"\x81"
STATUS = b"\x80"


def report(contents: str, size: int = 120) -> bytes:
    return b"\x02" + encode(bytes.fromhex(contents)).ljust(size, b"\0")


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        self.now += 0.001
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_find_ignores_other_vendors_and_merges_the_entries_of_one_monitor() -> None:
    assert [e["serial_number"] for e in find(FakeHid(entries=5))] == ["430000000"]


def test_the_frame_follows_the_report_number_and_zeros_follow_the_frame() -> None:
    hid = FakeHid()
    with UsbLink(hid=hid) as link:
        link.exchange(RESET)
    assert hid.written == [report("81")]


def test_a_frame_too_long_for_the_report_is_not_sent() -> None:
    hid = FakeHid()
    with UsbLink(hid=hid, report=0x01) as link, pytest.raises(FrameError):
        link.exchange(bytes((0x91,)) * 30)
    assert hid.written == []


def test_a_late_reply_is_dropped_before_the_next_question() -> None:
    hid = FakeHid()
    with UsbLink(hid=hid) as link:
        hid.to_read.append(report("91"))  # an old refusal
        assert link.exchange(STATUS).status.accepted
        assert link.discarded == 1


def test_the_reply_to_another_question_is_dropped() -> None:
    hid = FakeHid()
    original = hid.write

    def write(data: bytes) -> int:
        hid.to_read.append(report("81 A0 03 00 00 05"))
        return original(data)

    hid.write = write  # type: ignore[method-assign]
    with UsbLink(hid=hid) as link:
        assert link.exchange(b"\xa1").get(0xA1) == b"\0\0\x24"
        assert link.discarded == 1


def test_silence_is_a_timeout_and_the_next_frame_waits_50_ms() -> None:
    hid, clock = FakeHid(), Clock()
    hid.silent = True
    with UsbLink(hid=hid, clock=clock, sleep=clock.sleep, timeout=0.01) as link:
        with pytest.raises(TimeoutError):
            link.exchange(STATUS)
        hid.silent = False
        link.exchange(STATUS)
        assert len(clock.slept) == 1
        assert 0.03 < clock.slept[0] <= 0.05
        link.exchange(STATUS)
        assert len(clock.slept) == 1  # an answered frame needs no gap


def test_open_wants_exactly_one_monitor() -> None:
    hid = FakeHid(FakePm5(serial="430000001"))
    with pytest.raises(RuntimeError, match="no Concept2"):
        UsbLink("430000002", hid=hid).open()
    one = hid.enumerate()[1]
    hid.enumerate = lambda: [one, {**one, "serial_number": "430000002"}]  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="430000001, 430000002"):
        UsbLink(hid=hid).open()


def test_a_monitor_held_by_another_program_is_named_as_such() -> None:
    hid = FakeHid()

    def busy(path: bytes) -> None:
        raise OSError("open failed")

    hid.open_path = busy  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="another program"):
        UsbLink(hid=hid).open()


def test_a_command_the_monitor_does_not_know_is_answered_by_a_lone_status() -> None:
    """A real PM5 skips it and says that all is well: that is a reply, not a silence."""
    with UsbLink(hid=FakeHid(), timeout=0.05) as link:
        reply = link.exchange(b"\xaa")
    assert reply.status.accepted
    assert reply.items == ()


def test_the_gap_asked_for_is_kept_between_answered_frames() -> None:
    clock = Clock()
    with UsbLink(hid=FakeHid(), clock=clock, sleep=clock.sleep, gap=0.025) as link:
        link.exchange(STATUS)
        assert clock.slept == []
        link.exchange(STATUS)
    assert len(clock.slept) == 1
    assert 0 < clock.slept[0] <= 0.025


def test_a_wrong_frame_leaves_as_it_is_and_gets_no_reply() -> None:
    hid = FakeHid()
    with UsbLink(hid=hid) as link:
        link.send_raw(bytes.fromhex("F1 81 00 F2"))
        assert link.listen(silence=0.01) == []
        assert hid.written[0][:5] == bytes.fromhex("02 F1 81 00 F2")
        link.send_raw(encode(STATUS))
        assert [r[:5] for r in link.listen(silence=0.01)] == [bytes.fromhex("02 F1 81 81 F2")]


def test_an_extended_frame_reaches_the_address() -> None:
    hid = FakeHid()
    with UsbLink(hid=hid) as link:
        assert link.exchange(STATUS, destination=0xFD).status.accepted
    assert hid.written[0][:7] == bytes.fromhex("02 F0 FD 00 80 80 F2")


def test_the_trace_tells_what_was_thrown_away() -> None:
    hid, seen = FakeHid(), []
    with UsbLink(hid=hid, trace=lambda way, _: seen.append(way)) as link:
        original = hid.write

        def write(data: bytes) -> int:
            hid.to_read += [report("81 A0 03 00 00 05"), b"\x02" + bytes.fromhex("F1 81 00 F2")]
            return original(data)

        hid.write = write  # type: ignore[method-assign]
        link.exchange(b"\xa1")
    assert seen == [">", "<", "x", "<", "?", "<"]
