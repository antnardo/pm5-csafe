# Workouts

In Python, say what you want: `program` picks the route, sends the workout and reads back
what the monitor took. The call is the same over USB and Bluetooth.

```python
from pm5_csafe import Fixed, Goal, Interval, Intervals, Locked, Monitor, Stored, Variable
from pm5_csafe.fake import FakeLink

monitor = Monitor(FakeLink())  # or UsbLink(), or BluetoothLink("430000000")
monitor.program(Fixed(Goal.DISTANCE, 2000, split=500))
monitor.program(Fixed(Goal.CALORIES, 100))
monitor.program(Intervals(Interval(Goal.DISTANCE, 500, rest=30)))
monitor.program(Variable([Interval(Goal.TIME, 60, rest=60), Interval(Goal.DISTANCE, 250)]))
monitor.program(Stored(3))
```

It ends whatever is in progress: ask nobody to row. It raises `Refused` when the monitor
says no, `Locked` when it wants an authorisation (over USB, everything but a distance, a
time and the stored workouts), and `NotTaken` when it accepts and shows another workout.
`exact` in the result says whether the monitor gave the amount back, or only the kind.

The rest of this page is what travels. There are two routes. The document asks not to mix
them in one session **[p. 84]**.

| | Public | Proprietary |
| --- | --- | --- |
| Transport | USB and Bluetooth | Bluetooth, USB in part |
| Distance and time | yes | yes |
| Calories | accepted but not honoured on firmware 39 **[real]** | yes |
| Intervals | no | yes |
| Last step | GO_IN_USE | screen command |
| Numbers | low byte first | high byte first |

The public route has run on real monitors, over USB and Bluetooth. The proprietary route
passed over Bluetooth, on firmware 39, without any authorisation **[real]**; over USB the
same monitor refused it with error 128 **[real]**. See
[what is proven](README.md#what-is-proven). A **calorie goal by the public route is a
special case**: see below.

## Public route

Four frames for 2000 m with 500 m splits:

```text
> F1 86 86 F2      GO_FINISHED: end what is in progress, ignore the verdict
> F1 81 81 F2      RESET: must be accepted
> F1 21 03 D0 07 24 1A 07 05 05 80 F4 01 00 00 24 02 00 00 9F F2
> F1 85 85 F2      GO_IN_USE: must be accepted, and the state must be IN_USE
```

The third one in detail:

```text
21 03 D0 07 24          distance goal, 07D0 = 2000, metres
1A 07                   public wrapper
05 05 80 F4 01 00 00    split, distance (80), 000001F4 = 500
24 02 00 00             SET_PROGRAM 0: the workout just configured
```

Twenty minutes with 4 minute splits:

```text
> F1 20 03 00 14 00 1A 07 05 05 00 C0 5D 00 00 24 02 00 00 91 F2

20 03 00 14 00          time goal: 0 h, 20 min (14 is hexadecimal), 0 s
05 05 00 C0 5D 00 00    split, time (00), 00005DC0 = 24000 HUNDREDTHS of a second
```

The goal counts in seconds and the split in hundredths. 300 calories:

```text
> F1 23 02 2C 01 24 02 00 00 2A F2
```

This one carries no split: the public command knows time and distance only **[p. 55]**.
The monitor remembers the split of the workout before (see [limits](#limits)).

**A calorie goal by the public route is not honoured on firmware 39** **[real]**. Two
things happen, over USB and over Bluetooth alike:

- sent after a distance workout, with the distance split still remembered, it is refused
  with error 65: a distance split does not suit a calorie goal;
- sent with a calorie split of its own, the frame is **accepted**, and nothing in the
  reply says otherwise — but the monitor keeps the previous workout. Read the workout
  type back (see the proprietary table below for the codes): it stays distance or time,
  never calories (`0x0a`).

So **acceptance is not application**: on a calorie goal, read the type back to be sure it
was taken. Calories are only reached by the proprietary route: over Bluetooth, or over USB
with an authorisation from Concept2 (see
[the licence](commands.md#wrappers-two-languages-in-one)), which this project does not carry.

We send GO_IN_USE in its own frame, as figure 8 does **[p. 63]**: each step then has its
own verdict. Nothing says that it is required. Py3Row puts it after SET_PROGRAM, in the
same frame, and real monitors are used that way **[assumed]**. If the state is
not IN_USE afterwards, the library sends GO_IDLE and GO_IN_USE together, `F1 82 85 07 F2`,
an idea found in RowingExergame-VR **[assumed]**.

### Loading a stored workout

`SET_PROGRAM` carries a program number. `00` is the workout just configured. The other
numbers reach the monitor's own stored workouts: on firmware 39, `SET_PROGRAM 1` to
`SET_PROGRAM 10` followed by GO_IN_USE load and start the stored workout of that slot
**[real]**.

```text
> F1 24 02 03 00 25 F2      SET_PROGRAM 3: the third stored workout
> F1 85 85 F2               GO_IN_USE
```

Numbers 11 to 15 are refused with error 381, `wrong workout number` **[real]**. The
workout that a slot holds is loaded as it stands, whatever its kind; none of the stored
workouts we met was a calorie goal. What a slot contains is set on the monitor itself, not
over CSAFE.

## Proprietary route

2000 m with 400 m splits **[p. 88]**:

```text
> F1 76 18 01 01 03 03 05 80 00 00 07 D0 05 05 80 00 00 01 90 14 01 01 13 02 01 01 28 F2

76 18                   proprietary wrapper, 24 bytes inside
01 01 03                workout type 3: distance with splits
03 05 80 00 00 07 D0    duration: distance, 000007D0 = 2000
05 05 80 00 00 01 90    split: 400
14 01 01                configure the workout
13 02 01 01             screen: workout (01), prepare to row (01)
```

Everything fits in one frame, but each command may also travel in its own, with its own
wrapper **[p. 85]**. That helps when the transport carries small packets.

The workout is on the screen, and the state stays READY. At the first stroke it turns
OFFLINE, and never says FINISHED **[real]**: a program that waits for the end must read the
time and the distance instead. GO_IN_USE after the workout, `program(..., in_use=True)`,
should give the states of the public route; that it keeps the workout is **[assumed]**, so
`program` reads it back.

| Workout | Type | Unit byte |
| --- | --- | --- |
| Just row | 1 | none |
| Distance | 3 | `80`, metres |
| Time | 5 | `00`, hundredths of a second |
| Calories | 10 | `40`, calories |
| Time intervals | 6 | `00` |
| Distance intervals | 7 | `80` |
| Calorie intervals | 12 | `40` |
| Variable intervals | 8 | each its own |
| Variable intervals, one free rest at least | 9 | each its own |
| Watt-minutes | 11, intervals 13 | `C0` |

## Intervals

500 m, 30 s of rest, repeated until someone stops **[p. 91]**:

```text
> F1 76 15 01 01 07 03 05 80 00 00 01 F4 04 02 00 1E 14 01 01 13 02 01 01 0A F2

01 01 07                workout type 7: distance intervals
03 05 80 00 00 01 F4    500 m
04 02 00 1E             rest: 001E = 30 SECONDS, not hundredths
```

When intervals differ, each one is numbered from 0 and described in turn **[p. 94-96]**:

```text
18 01 00                interval 0
01 01 08                workout type 8, in the first interval only
17 01 01                this interval is a distance (00 time, 01 distance, 06 calories)
03 05 80 00 00 01 F4    500 m
04 02 00 3C             60 s of rest
14 01 01                configure this interval
18 01 01                interval 1, and so on
13 02 01 01             after the last one: prepare to row
```

The PM5 takes 50 intervals **[p. 98]**: the document says it for intervals with
undefined rest, we apply it to all. About five fit in a frame: cut the list between
two commands. For a fixed number of identical intervals, use this form too, since
nothing in the repeated form says how many.

### Rest as long as you like

`Interval(..., rest=None)`: the next interval starts when the rower does **[p. 96-97]**. The
intervals are described as above, with other types (03 time, 04 distance, 07 calories, 09
watt-minutes) and a rest of 0. After the last one come two more commands:

```text
> F1 76 45 18 01 00 01 01 08 17 01 04 03 05 80 00 00 00 64 04 02 00 00 06 04 00 00 32 C8 14 01 01 18 01 01 17 01 03 03 05 00 00 00 2E E0 04 02 00 00 06 04 00 00 32 C8 14 01 01 01 01 09 05 05 80 00 00 00 00 13 02 01 01 8F F2

17 01 04                distance, free rest
01 01 09                after the last interval: workout type 9
05 05 80 00 00 00 00    a split of 0 m, or the monitor adds the penalties of a biathlon
```

One interval repeated for ever has no such form: list it as many times as needed.

### Watt-minutes and targets

`Goal.WATT_MINUTES` counts work: 200 W for 5 minutes make 1000 watt-minutes. Types 11, and
13 for the repeated interval; unit byte `C0` **[p. 90, 93]**.

A target sets the pace boat: `Pace(125.0)` for 2:05 per 500 m, `Watts(200)`, or
`CaloriesPerHour(900)`, on an interval or on a whole workout. It goes by the proprietary
route.

```text
06 04 00 00 32 C8       target pace, 000032C8 = 13000 hundredths: 2:10 per 500 m
15 02 00 C8             target power, 200 W
16 02 03 84             target, 900 calories per hour
```

Free rest, watt-minutes and targets follow the document. **We have not tried them on a real
monitor** **[assumed]**, and the document gives no limits for watt-minutes.

## Limits

A value out of limits makes SET_PROGRAM, or the configuration, fail as a whole: the
frame is refused and nothing is programmed **[p. 50]**. The builders of the library
raise an error before anything is sent. They follow this table:

| | Shortest | Longest |
| --- | --- | --- |
| Distance, public | 100 m | 50,000 m (more on recent firmware) |
| Distance, proprietary | 100 m | 999,999 m |
| Time | 20 s | 9:59:59 |
| Calories | 5 | 65,535 |
| Interval, time | 20 s | 59:59 (99:59:59 for variable intervals, not in the library) |
| Interval, calories | 5 | 999 |
| Rest | 0 | 9:55 |
| Split, distance | 100 m | 60,000 m |
| Split, time | 20 s | 1:30:00 |
| Split, calories | 5 | 65,535 |
| Number of splits | 1 | 50 (30 on PM3 and PM4) |

**[p. 50-51]** The split causes most refusals: it has its own shortest
value, cannot exceed the goal, nor cut it in more than 50 parts. Our two monitors took
10,000 m by 100 m, 100 parts **[real]**; the library keeps to 50. 500 m by 50 m is out,
500 m by 100 m is right. A 200 m sprint with the usual 500 m split is refused with error 65.

**The monitor remembers the split** from one workout to the next, RESET included. After
2000 m with 500 m splits, a goal of 200 m sent alone is refused with error 65, and nothing
in your frame explains it **[real]**; that RESET keeps it is **[shared]**. Send a split
with every goal.

## After the command

The reply to a screen command says that it was received. The screen itself is drawn by
another task, two to five times a second: wait a second, or read GET_SCREEN_STATUS
(`86` inside a wrapper) until it returns 0 **[p. 65]**.

On the public route, the monitor still gives the previous goal for up to a second after
GO_IN_USE **[real]**. To be sure that the new one was taken, read the
[fine distance](commands.md#time-to-the-hundredth-distance-to-the-decimetre) for up to
two seconds: before the first stroke, it must equal the goal. It may not: a session
already started can leave its distance behind. 500 m programmed after a short row left
451 m to go **[real]**.

The clock starts at the **first stroke**, not at GO_IN_USE **[real]**: 15 s of waiting left it at zero. A time that stays
at zero is not a fault.

## Terminate

```text
> F1 76 04 13 02 01 02 60 F2

13 02 01 02             workout screen, terminate
```

## Display units

The same command changes what the monitor shows, without touching the workout
**[p. 107-108]**:

```text
> F1 76 04 13 02 01 20 42 F2

13 02 01 20             workout screen, value 20 hexadecimal = 32: watts
```

| Value | Shows |
| --- | --- |
| 30 (`1E`) | time and metres |
| 31 (`1F`) | pace per 500 m |
| 32 (`20`) | watts |
| 33 (`21`) | calories per hour |
| 46 (`2E`) | calories |

The document prints these values in decimal and the bytes in hexadecimal.

Forcing a unit this way **blanks the other lines of the screen** until a workout fills
them again **[real]**. The forced display survives Menu and RESET, but not a power-off; a
proprietary workout followed by terminate restores the lines. This command works over USB
as well as Bluetooth, without a licence **[real]**.
