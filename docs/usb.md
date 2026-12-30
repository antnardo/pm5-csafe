# Over USB

We have used this link on two monitors, firmware 39 and 908. What we have not checked
ourselves comes from the official document, from other public projects, or from another
team **[shared]**.

## Finding the monitor

The PM is a HID device: no driver to install. Its vendor number is `17A4`. The product
number depends on the monitor: our rower gives `0003` and our SkiErg `0023` **[real]**, public
traces show `0001` and `000A`, and other PM5s give `005F` **[shared]**.
**Compare the vendor only**, and choose between several monitors by serial number.

A HID library lists the same device several times, once per usage. A PM5 gives five
entries, with the same path and the same serial number **[shared]**: merge them, or your
program will believe that five monitors are there.

On macOS, a libusb program (`pyusb`) cannot take the device, which the system already
holds as a HID device **[assumed]**. Use `hidapi`, which goes through the system. On Linux, a udev rule
gives access without root:

```text
KERNEL=="hidraw*", ATTRS{idVendor}=="17a4", MODE="0660", TAG+="uaccess"
```

## Reports

Data travels in *reports* of fixed size. The first byte is the number of the report, the
frame follows, zeros fill the rest **[p. 12-13]**.

| Report | Payload |
| --- | --- |
| 1 | 20 bytes |
| 2 | 120 bytes, enough for any frame |
| 4 | 62 bytes, or 500 on recent firmware |

```text
02 F1 81 81 F2 00 00 00 ...      report 2, RESET, 116 zeros
```

The sizes differ between firmware versions. PyRow, which had them written in its code,
stopped working when an update in 2023 took report 4 from 62 to 500 bytes
([its issue 5](https://github.com/wemakewaves/PyRow/issues/5)). Report 2 has not moved.
Prefer it to report 1 even for short questions: the answer to a short question can be
long, and comes back truncated in report 1 **[shared]**.
When reading, offer a buffer for 501 bytes.

## One exchange

1. If the previous frame got no reply, wait until 50 ms have passed.
2. Empty the reports already waiting: they answer older questions.
3. Write one report. A frame is not cut over several reports by this library.
4. Read until a frame answers the commands sent, or until the time limit.

Step 2 is easily forgotten. Without it, one lost second makes every later reply answer
the question before.

A reply comes 4 to 13 ms after the report, over 617 exchanges **[real]**.

## What USB cannot do

- **No notifications**: to follow a session, ask again and again.
- **Limited proprietary commands** without authentication **[p. 7-8]**: no intervals. The
  authentication is not covered here.
- One program at a time, in practice, holds the device **[assumed]**.

A classic ESP32 has no USB host port, so the Arduino library does not offer USB. The
ESP32-S2, S3 and P4 have one; its HID driver is outside this project.

## In Python

```python
from pm5_csafe import Fixed, Goal, Monitor
from pm5_csafe.usb import UsbLink

with UsbLink() as link:
    monitor = Monitor(link)
    print(monitor.identity())
    monitor.program(Fixed(Goal.DISTANCE, 2000, split=500))
```

To do something each time the link opens, before the rest of the program uses it, give it a
function. If the function raises, the link closes and `open()` raises the same error.

```python
link = UsbLink()
link.on_open = lambda opened: print(Monitor(opened).identity())
```
