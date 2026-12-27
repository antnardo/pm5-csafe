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
| `workouts`, `readings` | workouts, measurements, notifications |
| `usb`, `bluetooth` | the two links |
| `monitor` | the usual tasks, over any link |
| `explain` | what each byte is for, also `python -m pm5_csafe` |
| `fake` | a simulated monitor, for tests |

Programming workouts and everything over USB have only run against simulators. The guide,
the proofs and the examples are in the
[repository](https://github.com/antnardo/pm5-csafe).
