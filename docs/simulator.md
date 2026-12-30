# The simulated monitor

`pm5_csafe.fake` is a PM5 in memory: enough to write a program and its tests without a
rowing machine. It is in the Python library only.

## In one minute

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
pm.wait(65)
print(monitor.status().state.name)       # FINISHED
```

Time stands still until you move it with `wait`, so a test gives the same result every
time. To watch it live, give it a clock: `FakePm5(clock=time.monotonic)`.

| To play the rower | |
| --- | --- |
| `start_rowing(speed, stroke_rate, at)` | row, now or from an instant to come |
| `stop_rowing(at)` | stop: PAUSED after 6 s |
| `row(seconds, metres)` | row that far, then stop, in one call |
| `press_menu()` | the Menu button |
| `cut_link()` | the cable or the radio is lost |

To test the links themselves, `UsbLink(hid=FakeHid(pm))` and
`BluetoothLink(name, connect=FakeRadio(pm).connect)` go through real reports and packets.
`FakeRadio` loses, delays, doubles or damages the frames you name with `Fault`.

## What it does by itself

Without a setting, it behaves as the two monitors we had in hand, firmware 39 and 908.

| Behaviour | Proof |
| --- | --- |
| Rowing without a workout: OFFLINE, every reading answered, every public order refused, until Menu or terminate | **[real]**, a goal **[shared]** |
| Orders in a wrapper are refused then too, except terminate | **[assumed]** |
| The clock starts with the first stroke | **[real]** |
| A proprietary workout without GO_IN_USE turns OFFLINE at the first stroke, and never FINISHED | **[real]** |
| When rowing stops, the pace, the power, the rate and the ordinary time stay on the screen, while the fine time goes on | **[real]** |
| A goal shorter than the split left by the workout before is refused | **[real]** |
| So is any goal of another kind than that split. Seen for 2 minutes and for 300 calories after 500 m; longer ones were not tried. (A calorie goal is not honoured even when accepted: [workouts](workouts.md).) | **[real]** |
| The error register keeps the first error, even once read | **[real]** |
| PAUSED after 6 s, 220 s if never begun. FINISHED after 220 s more | **[p. 48-50]** |
| Power and calories from the speed | **[p. 117]** |

## What you can ask of it

`FakePm5(quirks=Quirks(...))` turns on what some monitors do:

| Quirk | Effect |
| --- | --- |
| `rowing_already` | someone rowed before your program came: OFFLINE at once **[real]** |
| `remembered_split` | the split of the workout before, in metres **[real]** |
| `keeps_old_count` | the first goal after rowing starts with the old count **[real]** |
| `refuses_proprietary_workouts` | workouts of the proprietary route get error 128, for want of a licence. Our two monitors do it over USB **[real]**, the simulator does not unless asked |
| `ignores_public_calories` | a public calorie goal is accepted and the workout before stays, as on firmware 39 **[real]** |
| `strict_screen` | unknown display units are refused. Our monitors accept them **[real]** |
| `late_start` | GO_IN_USE is ignored in the frame that sets the goal **[assumed]** |

`FakePm5(refuse={0x24})` refuses the public commands you list.

## Several monitors, and addresses

`FakeChain(first, second)` ties monitors together, for [extended frames](frames.md#extended-frames).
Give each one its `address`. The first holds the USB, and only it hears standard frames.

```python
from pm5_csafe import encode
from pm5_csafe.fake import FakeChain, FakePm5

first, second = FakePm5("430000001"), FakePm5("430000002")
second.address = 7
FakeChain(first, second).answer(encode(b"\x80", destination=7))   # one reply, from 7
```

That a broadcast gets no reply is **[assumed]**.

## Extending it

The monitor has several hundred proprietary commands. To simulate one more, write a
subclass:

```python
from pm5_csafe.fake import FakePm5, Refusal

class WithBattery(FakePm5):
    def proprietary_read(self, code, now):
        if code == 0x97:                 # battery level, in percent
            return bytes([80])
        return super().proprietary_read(code, now)
```

| To redefine | When |
| --- | --- |
| `proprietary_read(code, now)` | a short command inside `76`, `77`, `7E` or `7F`. Return its data, `b""` for a bare acknowledgement, None if unknown |
| `proprietary_write(code, data, now)` | the same for a long command |
| `change_state(command, now)` | RESET, GO_IDLE and the like |
| `set_screen(kind, value, now)` | SET_SCREEN_STATE |
| `process(contents)` | the whole frame. Return `b""` to stay silent |

Raise `Refusal(error)` to refuse the frame. Any other exception goes through, so that a
mistake of yours is not taken for a refusal. `check_goal` and `set_goal` program a workout.

How a workout goes on in time is the part of `Session`. Give yours with
`FakePm5(session=MySession())`:

| To redefine | When |
| --- | --- |
| `counts(now)` | does a stroke given now open the workout? |
| `next_event(now, until)` | add your own instants, if `counts` changes at one of them |
| `rates(speed)` | seconds, metres and calories per second, 0 being the speed at rest |

`session.state_follows = False` detaches the state from the rowing.

## What it does not do

- Intervals: the last one programmed counts as a single goal, without rest.
- A force curve or heartbeats that follow the rowing: fill `pm.force` and `pm.heartbeats`
  yourself, `Monitor` reads them as it would on a real one.
- Targets, heart rate belts, and the Bluetooth rowing notifications.
- In a free session, a real fine distance may still count down from the old goal
  **[real]**. Here it counts up.
- A real RESET before the first stroke is sometimes accepted **[real]**. Here it never is.
- Terminate leaves OFFLINE at once. A real monitor takes up to 2 s **[real]**.

A program that works here still has to meet a real monitor.
