# pm5-csafe

Talk to a Concept2 PM5 rowing monitor over USB or Bluetooth: read measurements, reset,
program workouts, change the display units. Unofficial, not affiliated with Concept2.

```bash
pip install "./python[usb]"          # from a copy of the repository
pip install "./python[bluetooth]"
```

```python
from pm5_csafe import Monitor
from pm5_csafe.usb import UsbLink

with UsbLink() as link:
    print(Monitor(link).measurements())
```

```text
Measurements(seconds=125, metres=500, calories=32, pace_per_500m=125.0,
             strokes_per_minute=24, watts=179, heart_rate=142)
```

Time in seconds, distance in metres, pace in seconds per 500 m (125.0 is 2:05). A field is
`None` when the monitor did not answer that question.

Without a monitor, `FakeLink` answers in its place:

```python
from pm5_csafe import Monitor
from pm5_csafe.fake import FakeLink

print(Monitor(FakeLink()).reset().state.name)  # READY
```

| Module | Role |
| --- | --- |
| `frame` | build, read, cut and join frames |
| `commands`, `reply` | lay out commands, read answers |
| `programs` | workouts as objects, for `Monitor.program` |
| `workouts`, `readings` | frames of the workouts, measurements, notifications |
| `notifications` | strokes, splits, summary and force curve, over Bluetooth |
| `usb`, `bluetooth` | the two links |
| `monitor` | the usual tasks, over any link |
| `explain` | what each byte is for, also `python -m pm5_csafe` |
| `error_codes` | what an error number means, also `python -m pm5_csafe --error 65-1000` |
| `fake` | a [simulated monitor](https://github.com/antnardo/pm5-csafe/blob/main/docs/simulator.md), for tests: a rower, time you move at will, refusals and faults |

The USB link has run on firmware 39, on a rower: measurements, reset, workouts of the
public route and display units. That monitor refused the workouts of the proprietary route over
USB, and took them over Bluetooth. The guide, the proofs and the
examples are in the
[repository](https://github.com/antnardo/pm5-csafe).
