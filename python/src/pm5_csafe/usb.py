"""USB link. Needs ``hidapi`` (``pip install "pm5-csafe[usb]"``).

The PM is a HID device. A frame travels in a report: one byte of report number, the
frame, zeros up to the size of the report.
"""

import time
from collections.abc import Callable
from typing import Any, Self

from pm5_csafe.frame import FrameAssembler, FrameError, encode
from pm5_csafe.link import LinkBase, Trace
from pm5_csafe.reply import Reply, answers_or_skips, parse

VENDOR_ID = 0x17A4
REPORTS = {0x01: 20, 0x04: 62, 0x02: 120}
"""Report number to payload size. Report 4 holds 500 bytes on recent firmware."""

DEFAULT_REPORT = 0x02
FRAME_GAP = 0.05
"""Seconds between two frames when the first got no answer."""

_LONGEST_REPORT = 501


def _hidapi() -> Any:
    try:
        import hid
    except ImportError as error:
        raise RuntimeError('hidapi is missing: pip install "pm5-csafe[usb]"') from error
    return hid


def find(hid: Any = None) -> list[dict[str, Any]]:
    """The PMs plugged in, one entry per serial number.

    Only the vendor is compared: the product number differs between monitors. hidapi may
    list one device several times, once per HID usage: these entries are merged.
    """
    hid = hid or _hidapi()
    found: dict[str, dict[str, Any]] = {}
    for entry in hid.enumerate():
        if entry.get("vendor_id") == VENDOR_ID:
            found.setdefault(entry.get("serial_number") or str(entry.get("path")), entry)
    return [found[key] for key in sorted(found)]


class UsbLink(LinkBase):
    """A PM on a USB cable. Without a serial number, the only one plugged in.

    ``gap``: seconds between two frames, even when the first was answered. A PM5 needs none.
    """

    def __init__(
        self,
        serial: str | None = None,
        timeout: float = 2.0,
        report: int = DEFAULT_REPORT,
        trace: Trace | None = None,
        hid: Any = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        gap: float = 0.0,
    ) -> None:
        super().__init__(trace)
        self._serial = serial
        self._timeout = timeout
        self._report = report
        self._hid = hid
        self._clock = clock
        self._sleep = sleep
        self._device: Any = None
        self._gap = gap
        self._sent_at: float | None = None
        self._unanswered = False
        self.discarded = 0
        """Reports that were not the reply to the question asked."""

    def open(self) -> Self:
        if self._device is not None:
            return self
        hid = self._hid or _hidapi()
        entries = find(hid)
        if self._serial is not None:
            entries = [e for e in entries if e.get("serial_number") == self._serial]
        if not entries:
            raise RuntimeError("no Concept2 monitor on USB")
        if len(entries) > 1:
            serials = ", ".join(str(e.get("serial_number")) for e in entries)
            raise RuntimeError(f"several monitors, give a serial number: {serials}")
        device = hid.device()
        try:
            device.open_path(entries[0]["path"])
        except OSError as error:
            raise RuntimeError(f"cannot open the monitor, is another program using it? {error}") from error
        self._device = device
        return self._ready()

    def close(self) -> None:
        if self._device is not None:
            self._device.close()
            self._device = None

    def exchange(self, contents: bytes, destination: int | None = None) -> Reply:
        """``destination``: an address, for an extended frame."""
        self._send(encode(contents, destination))
        self._unanswered = True
        assert self._sent_at is not None
        reply = self._wait(contents, self._sent_at + self._timeout)
        self._unanswered = False
        return reply

    def send_raw(self, frame: bytes) -> None:
        """Send a frame as it is, wrong ones included, without waiting for a reply."""
        self._send(frame)
        self._unanswered = True

    def listen(self, silence: float = 0.3) -> list[bytes]:
        """The reports that come, number included, until nothing does for ``silence`` seconds."""
        self._opened()
        reports = []
        while report := self._read(max(1, round(silence * 1000))):
            reports.append(report)
        return reports

    def _opened(self) -> Any:
        if self._device is None:
            raise RuntimeError("the link is not open")
        return self._device

    def _send(self, frame: bytes) -> None:
        device = self._opened()
        size = REPORTS[self._report]
        if len(frame) > size:
            raise FrameError("length", f"a frame of {len(frame)} bytes in a report of {size}")
        self._respect_gap()
        while self._read(1):  # a late reply answers an earlier question
            self.discarded += 1
        self._note(">", frame)
        if device.write(bytes((self._report,)) + frame.ljust(size, b"\0")) < 0:
            raise ConnectionError("the monitor refused the report")
        self._sent_at = self._clock()

    def _respect_gap(self) -> None:
        if self._sent_at is None:
            return
        gap = max(FRAME_GAP, self._gap) if self._unanswered else self._gap
        missing = self._sent_at + gap - self._clock() if gap else 0.0
        if missing > 0:
            self._sleep(missing)

    def _read(self, timeout_ms: int) -> bytes:
        # Room for the largest report. Never 0: hidapi takes it as "wait for ever".
        return bytes(self._device.read(_LONGEST_REPORT, timeout_ms))

    def _wait(self, contents: bytes, deadline: float) -> Reply:
        while (left := deadline - self._clock()) > 0:
            report = self._read(max(1, round(left * 1000)))
            # A new assembler each time: a frame never spans two reports.
            for frame in FrameAssembler().feed(report[1:]):
                self._note("<", frame)
                try:
                    reply = parse(frame)
                except FrameError:
                    self.discarded += 1
                    self._note("?", frame)
                    continue
                if answers_or_skips(reply, contents):  # the queue was emptied first
                    return reply
                self.discarded += 1
                self._note("x", frame)
        raise TimeoutError("no reply from the monitor")
