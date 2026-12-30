# Over Bluetooth

The PM5 is a Bluetooth Low Energy device. Two of its services matter here: one carries
CSAFE frames, the other sends the measurements by itself.

## Finding the monitor

The PM5 advertises when its *Connect* screen is open: More Options, then Turn Wireless
ON **[BLE p. 6]**. Its name is `PM5` and its serial number, with a suffix on some:

```text
PM5 430000000
PM5 430000000 Row
PM5 430000000 Ski
```

Compare the whole number, then allow a suffix. In a room full of monitors, taking the
first name that starts with `PM5` programs the neighbour's. On macOS and iOS, the
address given by the system is not that of the monitor and changes from one computer to
another: only the name is stable.

A PM5 seems to accept one connection at a time: if it is invisible, look for the phone
that holds it **[assumed]**. It forgets its pairing when it powers down **[BLE p. 6]**.

## Services

Every UUID has the form `CE06xxxx-43E5-11E4-916C-0800200C9A66`.

| xxxx | What | Use |
| --- | --- | --- |
| `0020` | control service | |
| `0021` | CSAFE commands | write |
| `0022` | CSAFE replies | read, and notify |
| `0030` | rowing service | |
| `0031` | time, distance, states, drag factor | notify, 19 bytes |
| `0032` | speed, stroke rate, heart rate, pace | notify, 17 bytes |
| `0033` | intervals, average power, calories | notify, 20 bytes |
| `0034` | sample rate: 0 = 1 s, 1 = 500 ms, 2 = 250 ms, 3 = 100 ms | write |
| `0035` | lengths, times and forces of the stroke | notify, 20 bytes |
| `0036` | power, calories per hour, stroke count | notify, 15 or 18 bytes |
| `0037`, `0038` | a split or an interval that ends: time, distance, rest, averages | notify, 18 and 19 bytes |
| `0039`, `003A` | summary at the end of the workout | notify, 20 and 19 bytes |
| `003D` | force curve, in several notifications | notify |

The documents give `0022` as readable only. Real monitors accept a subscription to it
**[real]**.

## Sending: 20 bytes per write

A frame holds 120 bytes, a Bluetooth packet 20 **[BLE p. 7]**. Cut the frame *after*
stuffing, and write the pieces in order, with response:

```text
> F1 76 18 01 01 03 03 05 80 00 00 07 D0 05 05 80 00 00 01 90      20 bytes
> 14 01 01 13 02 01 01 28 F2                                        9 bytes
```

The cut may fall in the middle of a command, or of a stuffed pair: the PM joins the
pieces before reading **[simulator]**. If you prefer to depend on nothing, give each
proprietary command its own frame **[p. 85]**.

## Receiving: two ways, one rule

**By notification.** Subscribe *before* the first write. A reply of more than 20 bytes
comes in several notifications **[simulator]**: join them until `F2`.

**By reading.** Our PM5, firmware 39, refuses it: `0022` only notifies **[real]**. Where it
is allowed: write to `0021`, wait, read `0022`. The value is the whole frame, from
`F1` to `F2` **[real]**. But `0022` is a box that keeps the last reply: read too early,
it returns the previous one.

**The rule**, in both cases: a reply is yours if

1. bit 7 of its status is the one expected: the opposite of the last reply you accepted;
   the same if this one is a refusal; always 1 after RESET **[real]**, and
2. the codes it returns are among those you sent.

A command the monitor does not know is skipped: the reply is then the status alone, without
any code **[real]**. Rule 1 is all that tells it from an older one.

```text
> F1 86 86 F2      GO_FINISHED
< F1 11 11 F2      11: bit 7 = 0 as before, REJECTED. no workout to end
> F1 81 81 F2      RESET
< F1 81 81 F2      81: bit 7 = 1, accepted, READY. Here is the answer to RESET
```

Bit 7 belongs to the monitor, not to the link: a program asking over USB at the same time
moves it too, and the rule then drops good replies **[real]**. Use one link at a time.

After a silence, rule 1 no longer holds: nobody knows whether the PM processed the lost
frame, and so which bit to expect. The library then sends a *probe*, a harmless read not
asked since (`91`, `94` or `A7`): the reply that contains its code gives bit 7 back.

Measured on a PM5 with firmware 39: 100 replies to 100 frames, 195 ms each from a Mac,
31 ms over USB **[real]**.

## Measurements without asking

Subscribe to a characteristic of the rowing service and the PM5 sends it by itself
**[real]**. For most programs this replaces GET_DISTANCE and the like. `0031`:

```text
D4 30 00 88 13 00 03 01 01 01 02 D0 07 00 D0 07 00 80 78

D4 30 00    0030D4 = 12500 hundredths of a second: 125 s
88 13 00    001388 = 5000 tenths of a metre: 500 m
03 01 01    workout type, interval type, workout state
01 02       rowing, stroke state
D0 07 00    total work distance
D0 07 00    workout duration
80          its unit: metres
78          drag factor: 120
```

These are not CSAFE frames: no start, no checksum, always low byte first **[p. 17-22]**.

A heart rate of 255 means that there is no belt **[p. 18]**.

In Python, `subscribe` gives the bytes and `notifications.DECODERS` the function that reads
them. `ForceCurve` joins the pieces of `003D`. We have not checked `0035`, `0037` to `003A` and
`003D` on a real monitor: their layout is that of the document **[assumed]**.

```python
from pm5_csafe.bluetooth import BluetoothLink, uuid
from pm5_csafe.notifications import DECODERS


def follow(link: BluetoothLink) -> None:
    read = DECODERS[0x0035]
    link.subscribe(uuid(0x0035), lambda data: print(read(data)))
```

## On an ESP32, with ArduinoBLE

Three behaviours of the library explain most surprises. We read them in the source of
version 2.1.0, without a real monitor **[simulator]**:

- `readValue()` asks the PM5 **only if the last notification has been read**. Otherwise
  it returns that notification, from memory.
- One characteristic keeps **one** value. Of two notifications received between two
  passes of `loop()`, the second erases the first.
- Nothing is received unless the program calls the library: `BLE.poll()`.

Hence the design of `BluetoothLink`: a `BLEUpdated` handler takes each notification as
it comes, and reading is only a second chance.

```cpp
#include <ArduinoBLE.h>
#include <Pm5Csafe.h>
#include <Pm5Bluetooth.h>

pm5::BluetoothLink bluetooth;
pm5::Monitor monitor(bluetooth);

void setup() {
  BLE.begin();
  if (bluetooth.connect("430000000")) monitor.startPublic(pm5::Goal::Distance, 2000, 500);
}

void loop() { BLE.poll(); }
```

## On a computer, with Python

```python
from pm5_csafe import Monitor
from pm5_csafe.bluetooth import BluetoothLink

with BluetoothLink("430000000") as link:
    print(Monitor(link).reset().state.name)
```

On macOS, the terminal that runs the program needs the Bluetooth permission (System
Settings, Privacy & Security). Without it the system kills the program without a Python
error.
