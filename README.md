# pm5-csafe

Talk to a Concept2 PM5 rowing monitor from Python or from an ESP32: read the distance
and the power, reset, program a workout, change the units on the screen, over USB or
Bluetooth.

Unofficial project, not affiliated with Concept2. Concept2 and PM5 are trademarks of
their owner.

## The goal

The PM5 understands a public protocol, CSAFE, and Concept2 publishes its commands. Between
that list and a workout on the screen remain a checksum that must itself be escaped,
frames cut into packets of 20 bytes, replies that look like success and are refusals, and
others that belong to the question before.

This project does that part, and explains it:

- a **Python library**, without dependencies except for the transport you choose;
- an **Arduino library** with the same core, and Bluetooth for the ESP32;
- a **[simulated PM5](docs/simulator.md)**, in Python, to write and test a program without
  a rowing machine;
- a **[guide](docs/README.md)** where each byte is explained, USB and Bluetooth
  separately, with [what cost us time](docs/what-cost-us-time.md) and
  [the errors we found in the official document](docs/official-document-errors.md).

```python
from pm5_csafe import Fixed, Goal, Monitor
from pm5_csafe.bluetooth import BluetoothLink

with BluetoothLink("430000000") as link:  # the number on the Connect screen
    monitor = Monitor(link)
    monitor.program(Fixed(Goal.DISTANCE, 2000, split=500))
    print(monitor.measurements())
```

`measurements()` asks once and returns what the monitor shows at that moment. After 500 m
rowed in 2:05, on the simulator:

```text
Measurements(seconds=125, metres=500, calories=32, pace_per_500m=125.0,
             strokes_per_minute=24, watts=179, heart_rate=142)
```

Just after the start, before the first stroke, everything is 0. Call it again, once or
twice a second, to follow a session. Each field is explained in
[what `measurements()` returns](docs/commands.md#what-measurements-returns).

The same start on an ESP32:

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

## Before you rely on it

The library is young, and has met few monitors:

| Part | Tried on |
| --- | --- |
| Python over USB: status, measurements, reset, workout of the public route, display units | firmware 39, on a rower |
| Python over USB: workouts and intervals of the proprietary route | firmware 39, which **refused** them, with error 128 |
| Python over Bluetooth: measurements, workouts of both routes, display units | firmware 39, on a rower |
| Python: targets, free rest, watt-minutes, force curve, battery, notifications of strokes and splits | the simulator or the document only |
| `Monitor.program`, stored workouts | the simulator only; the frames and their order were seen on firmware 39 |
| Arduino library | the simulator only |

The protocol itself, with programs of our own, in December 2026:

| Machine | Firmware | Tried over |
| --- | --- | --- |
| Rower | 39 | USB and Bluetooth |
| SkiErg | 908 | USB |

Both behaved the same way.
The guide marks each fact with its proof: [what is proven](docs/README.md#what-is-proven).
If you try the library on your PM5, please open an issue with the bytes, the model and the
firmware version, whether it works or not.

## The means

1. **Frames** are built and read by a small core, written twice, in Python and C++. The
   same [test vectors](vectors/vectors.tsv) check both; many come from the samples of
   the official document, after verification.
2. **A reply is accepted only if it answers the question**: bit 7 of its status has
   changed, and it speaks of the commands that were sent.
3. **After a silence**, the Bluetooth link asks something harmless to find its bearings
   before the next command.
4. **A refusal is never silent**: Python raises `Refused` with the error of the monitor,
   C++ returns an `Outcome`.

## Installation

Python 3.13 or later. The package is not on PyPI: install it from a copy of this
repository.

```bash
pip install "./python[usb]"          # hidapi
pip install "./python[bluetooth]"    # bleak
```

Arduino: copy this repository in the `libraries` folder of your sketchbook, and install
`ArduinoBLE`. Compiled with the ESP32 core 3.3.5 and ArduinoBLE 2.1.0. The core without
Bluetooth compiles on other boards.

## Try it without a rowing machine

The Python examples run on a simulated monitor, and show the bytes:

```bash
python python/examples/detect_refusal.py
```

```text
simulated monitor
> F1 21 03 D0 07 24 1A 07 05 05 80 B8 0B 00 00 24 02 00 00 D9 F2
< F1 11 1A 00 0B F2
> F1 1A 01 C9 D2 F2
< F1 81 1A 04 C9 02 41 00 15 F2
REJECTED 65 the split does not suit the workout
```

With a real one, add `--usb` or `--bluetooth 430000000`. `check_monitor.py` tries the main
functions one after the other and sums up what worked. It tries one route at a time,
because Concept2 asks programs not to mix them in one session: go back to the main menu
between the two.

```bash
python python/examples/check_monitor.py --route public --bluetooth 430000000
python python/examples/check_monitor.py --route proprietary --bluetooth 430000000
```

In your own tests, `FakePm5` plays the monitor and the rower, and time goes by when you
say so:

```python
from pm5_csafe import Goal, Monitor
from pm5_csafe.fake import FakeLink, FakePm5
from pm5_csafe.workouts import public

pm = FakePm5()
monitor = Monitor(FakeLink(pm))
monitor.start_public(public(Goal.DISTANCE, 500))

pm.start_rowing(speed=4.0)               # metres per second: 2:05 per 500 m
pm.wait(60)                              # one minute later, at once
print(monitor.measurements().metres)     # 240
```

It can also refuse, lose or delay replies, and several monitors can share a cable:
[the simulated monitor](docs/simulator.md).

To read any frame:

```bash
python -m pm5_csafe F1 76 04 13 02 01 20 42 F2
```

```text
F1                 start
76 04              wrapper SET_CONFIG, 4 bytes inside
13 02                SET_SCREEN_STATE, 2 bytes of data
01 20                data
42                 checksum
F2                 stop
```

## Examples

| Task | Python | Arduino |
| --- | --- | --- |
| Build and explain a frame | `python -m pm5_csafe` | [Frames](examples/Frames/Frames.ino) |
| Explain an error number | `python -m pm5_csafe --error 65-1000` | |
| Read state and measurements | [read_state.py](python/examples/read_state.py) | [ReadState](examples/ReadState/ReadState.ino) |
| Receive measurements | [live_measurements.py](python/examples/live_measurements.py) | [LiveMeasurements](examples/LiveMeasurements/LiveMeasurements.ino) |
| Reset | [reset.py](python/examples/reset.py) | [Reset](examples/Reset/Reset.ino) |
| Distance, time, calories | [start_workout.py](python/examples/start_workout.py) | [StartWorkout](examples/StartWorkout/StartWorkout.ino) |
| Intervals | [intervals.py](python/examples/intervals.py) | [Intervals](examples/Intervals/Intervals.ino) |
| Display units | [display_units.py](python/examples/display_units.py) | [DisplayUnits](examples/DisplayUnits/DisplayUnits.ino) |
| Detect a refusal | [detect_refusal.py](python/examples/detect_refusal.py) | [DetectRefusal](examples/DetectRefusal/DetectRefusal.ino) |
| A frame too long for one packet | [long_frame.py](python/examples/long_frame.py) | [LongFrame](examples/LongFrame/LongFrame.ino) |

## Limits

- No authentication: the proprietary commands that need it stay closed. On our PM5 that
  includes intervals and the workouts of the proprietary route, but not the display units.
- No multi-machine racing.
- No USB from an ESP32.
- PM3 and PM4 speak CSAFE over USB too, but nothing here was checked against them.
- The simulator follows the document, corrected by what two real PM5 did. Where neither
  says anything, it guesses, and the guide says **[assumed]**. It has no intervals.

## Development

```bash
cd python
uv sync --all-extras
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

The tests also compile the C++ core and its Bluetooth link on the computer, with
`clang++` or `g++`.

## Credits

Concept2 publishes the [two documents](docs/README.md#official-documents) that this work
rests on. A team that works with PM5 monitors over USB shared what it saw on real ones: these facts
are marked **[shared]** in the guide. Several public projects gave ideas or facts; none of their code is here:
[pm5-base](https://github.com/ergarcade/pm5-base),
[ErgCompetePM](https://github.com/addixon/ErgCompetePM),
[Py3Row](https://github.com/droogmic/Py3Row),
[PyRow](https://github.com/wemakewaves/PyRow) and
[RowingExergame-VR](https://github.com/wanglijie34/RowingExergame-VR).

## License

[MIT](LICENSE)
