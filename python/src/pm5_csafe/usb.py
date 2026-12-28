"""USB link. Needs ``hidapi`` (``pip install "pm5-csafe[usb]"``).

The PM is a HID device. A frame travels in a report: one byte of report number, the
frame, zeros up to the size of the report.
"""

import time
from collections.abc import Callable
from typing import Any, Self

from pm5_csafe.frame import FrameAssembler, FrameError, encode
from pm5_csafe.link import LinkBase, Trace
from pm5_csafe.reply import Reply, answers, parse

VENDOR_ID = 0x17A4
REPORTS = {0x01: 20, 0x04: 62, 0x02: 120}
"""Report number to payload size. Report 4 holds 500 bytes on recent firmware."""

DEFAULT_REPORT = 0x02
FRAME_GAP = 0.05
"""Seconds between two frames when the first got no answer."""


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
    """A PM on a USB cable. Without a serial number, the only one plugged in."""

    def __init__(
        self,
        serial: str | None = None,
        timeout: float = 2.0,
        report: int = DEFAULT_REPORT,
        trace: Trace | None = None,
        hid: Any = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        super().__init__(trace)
        self._serial = serial
        self._timeout = timeout
        self._report = report
        self._hid = hid
        self._clock = clock
        self._sleep = sleep
        self._device: Any = None
        self._unanswered_since: float | None = None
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
        return self

    def close(self) -> None:
        if self._device is not None:
            self._device.close()
            self._device = None

    def exchange(self, contents: bytes) -> Reply:
        if self._device is None:
            raise RuntimeError("the link is not open")
        frame = encode(contents)
        size = REPORTS[self._report]
        if len(frame) > size:
            raise FrameError("length", f"a frame of {len(frame)} bytes in a report of {size}")
        self._respect_gap()
        while self._read(1):  # a late reply answers an earlier question
            self.discarded += 1
        self._note(">", frame)
        if self._device.write(bytes((self._report,)) + frame.ljust(size, b"\0")) < 0:
            raise ConnectionError("the monitor refused the report")
        sent = self._clock()
        self._unanswered_since = sent
        reply = self._wait(contents, sent + self._timeout)
        self._unanswered_since = None
        return reply

    def _respect_gap(self) -> None:
        if self._unanswered_since is not None:
            missing = self._unanswered_since + FRAME_GAP - self._clock()
            if missing > 0:
                self._sleep(missing)

    def _read(self, timeout_ms: int) -> bytes:
        # Room for the largest report. Never 0: hidapi takes it as "wait for ever".
        return bytes(self._device.read(501, timeout_ms))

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
                    continue
                if answers(reply, contents):
                    return reply
                self.discarded += 1
        raise TimeoutError("no reply from the monitor")
