# Commands and replies

## Three kinds of commands

| Kind | Code | Layout |
| --- | --- | --- |
| Short | `80` to `FF` | the code alone |
| Long | `00` to `7F` | code, byte count, data |
| Wrapped | in `1A`, `76`, `77`, `7E` or `7F` | wrapper, byte count, a list of commands |

The first bit decides how to read on: below `80`, a byte count follows. Read a frame
from left to right and skip the data. A program that looks for codes anywhere in the
frame will take a distance of 133 m (`85 00`) for the command GO_IN_USE (`85`).

## Wrappers: two languages in one

Monitor commands exist only inside a wrapper. The same number means something else
outside:

| Code | Alone in the frame | Inside a wrapper |
| --- | --- | --- |
| `13` | SET_TIMEOUT | SET_SCREEN_STATE |
| `86` | GO_FINISHED | GET_SCREEN_STATUS |
| `A0` | GET_TIME | GET_WORK_TIME |

There are two families, and they do not even agree on the order of bytes:

| | Public, `1A` | Proprietary, `76` `77` `7E` `7F` |
| --- | --- | --- |
| Commands | a few **[p. 55]** | all |
| Numbers | low byte first | high byte first |
| USB | yes | limited without authentication **[p. 7-8]** |
| Bluetooth | yes | yes **[p. 7-8]** |

500 m as a split, in both:

```text
1A 07  05 05 80 F4 01 00 00     public: 000001F4 written F4 01 00 00
76 07  05 05 80 00 00 01 F4     proprietary: 000001F4 written 00 00 01 F4
```

The document asks programs to use either the public or the proprietary set, not both at
once **[p. 7, p. 84]**.

**About the licence.** Page 65 says that a larger set of proprietary commands is available
to developers who sign a licensing agreement with Concept2, and to ask its support. It
does not say which commands belong to that set. Page 8 says that Bluetooth gives access to
all the proprietary commands, while USB asks for authentication. This project uses only
commands printed in the public document, and contains nothing to authenticate. Before you
ship a product, ask Concept2.

## Replies

A reply starts with a [status byte](status.md), then answers the commands in order.

**A read** returns its code, a byte count, data:

```text
> F1 A1 A1 F2                    GET_DISTANCE
< F1 81 A1 03 F4 01 24 F3 02 F2

F1              start
81              status: accepted, READY
A1 03           answer to GET_DISTANCE, 3 bytes
F4 01 24        01F4 = 500, in metres
F3 02           checksum F2, stuffed
F2              stop
```

**A public write** returns nothing of its own on our two monitors: the status is the
acknowledgement, and the wrapper comes back empty **[real]**:

```text
> F1 21 03 F4 01 24 1A 07 05 05 80 F4 01 00 00 24 02 00 00 BD F2
< F1 81 1A 00 9B F2

81              status: accepted. That is the answer to 21 and 24
1A 00           public wrapper, 0 bytes inside: the split is taken
```

The samples of the document show more, `81 21 1A 01 05 24` **[p. 86]**. Accept both, and
rely on the status only.

**A proprietary write** returns its code, with *no* byte count **[p. 90-98] [real]**:

```text
> F1 76 04 13 02 01 1E 7C F2
< F1 85 76 01 13 E1 F2

76 01           wrapper, 1 byte inside
13              SET_SCREEN_STATE: done
```

This is the trap of the format: the table on page 11 promises a byte count after every
code, and a parser that believes it reads `21 1A` as "26 bytes follow". The rule we use:
a code below `80` is an acknowledgement and stands alone, except a wrapper, which has a
byte count.

**A state command** (`81` to `88`) and GET_STATUS return the status alone **[p. 63]**.

**A refusal** stops the frame at the command refused. What was answered before stays in the
reply **[real]**: 500 m with a split of 50 m returns `11 1A 00`, where `11` says refused
and `1A 00` only that the split had been received.

**An unknown command** is skipped, and the following ones are processed **[p. 10]**. So
check that each answer you need is there: absence is not zero.

## The commands you will use

| Code | Name here | Data or answer |
| --- | --- | --- |
| `80` | GET_STATUS | the status alone |
| `81` | RESET | |
| `82` `85` `86` `87` | GO_IDLE, GO_IN_USE, GO_FINISHED, GO_READY | |
| `91` | GET_VERSION | manufacturer, class, model, hardware (2), firmware (2) |
| `94` | GET_SERIAL | 9 digits in ASCII |
| `A0` | GET_TIME | hours, minutes, seconds |
| `A1` | GET_DISTANCE | 2 bytes, unit |
| `A3` | GET_CALORIES | 2 bytes |
| `A6` | GET_PACE | 2 bytes, unit |
| `A7` | GET_CADENCE | 2 bytes, unit |
| `B0` | GET_HEART_RATE | 1 byte |
| `B4` | GET_POWER | 2 bytes, unit |
| `20` `21` `23` | SET_TIME_GOAL, SET_DISTANCE_GOAL, SET_CALORIE_GOAL | see [workouts](workouts.md) |
| `24` | SET_PROGRAM | `00 00`: the workout just configured |
| `1A` + `A0` | GET_WORK_TIME | 5 bytes, see below |
| `1A` + `A3` | GET_WORK_DISTANCE | 5 bytes, see below |
| `1A` + `C9` | GET_ERROR_VALUE | 2 bytes: why the last frame was refused |

The complete list is on pages 51 to 55 of the official document.

## Units

The document shows `21` for kilometres and `58` for watts **[p. 86]**. `24` for metres
comes from other projects, and is what this library sends **[assumed]**.

GET_PACE is in seconds per **kilometre**, not per 500 m, with the unit code `39`. The
document does not say it. The power read at the same time confirms it: 59 W came with 362 s
per kilometre, and the formula gives 362.1 **[real]**. 2:00 per 500 m arrives as 240. The Bluetooth notification 0x0032, on the contrary, is in hundredths of a second per 500 m
**[p. 18]**.

To check a pace against a power: `watts = 2.8 / pace³`, with the pace in seconds per
metre **[p. 117]**. At 2:00 per 500 m, pace = 0.24 and the power is 203 W.

## What measurements() returns

One frame asks seven questions, and one reply answers them. Here 500 m have been rowed in
2:05, on the simulator:

```text
> F1 A0 A1 A3 A6 A7 B4 B0 A7 F2
< F1 89 A0 03 00 02 05 A1 03 F4 01 24 A3 02 20 00 A6 03 FA 00 39 A7 03 18 00 54 B4 03 B3 00 58 B0 01 8E 32 F2
```

In Python, `print(monitor.measurements())` gives:

```text
Measurements(seconds=125, metres=500, calories=32, pace_per_500m=125.0,
             strokes_per_minute=24, watts=179, heart_rate=142)
```

| Python | C++ | In the reply | Meaning |
| --- | --- | --- | --- |
| `seconds=125` | `seconds` | `A0 03 00 02 05` | 0 h, 2 min, 5 s, in whole seconds |
| `metres=500` | `metres` | `A1 03 F4 01 24` | whole metres |
| `calories=32` | `calories` | `A3 02 20 00` | total calories **[p. 52]** |
| `pace_per_500m=125.0` | `pacePerKm` = 250 | `A6 03 FA 00 39` | seconds: 125.0 is 2:05 per 500 m. C++ keeps the value received, per kilometre |
| `strokes_per_minute=24` | `strokesPerMinute` | `A7 03 18 00 54` | rate of the stroke **[p. 52]** |
| `watts=179` | `watts` | `B4 03 B3 00 58` | power of the stroke, not an average **[p. 52]** |
| `heart_rate=142` | `heartRate` | `B0 01 8E` | beats per minute |

What to expect:

- **Before the first stroke, zeros.** A pace of `0.0` means that nobody rows, not that
  someone is infinitely fast.
- **`None` in Python, `-1` in C++**: the monitor did not answer that question. It is not
  zero.
- **It is a snapshot.** Nothing arrives by itself: call it again to follow a session.
  Over Bluetooth, [notifications](bluetooth.md#measurements-without-asking) do it without
  asking.
- **No answer at all** raises `TimeoutError` in Python; in C++ the `Outcome` is not `Ok`.

Two points are **not known** on a real monitor. On a distance goal, the fine distance
counts down (next section): does `metres` do the same? And without a heart rate belt, is
`heart_rate` 0, or 255 as in the Bluetooth notification **[BLE p. 18]**? Treat both
as "no belt".

## Time to the hundredth, distance to the decimetre

GET_TIME gives whole seconds and GET_DISTANCE whole metres. The public wrapper does
better, without authentication:

```text
> F1 1A 02 A0 A3 1B F2
< F1 81 1A 0E A0 05 80 0C 00 00 61 A3 05 AE 01 00 00 03 D7 F2

1A 0E                   public wrapper, 14 bytes inside
A0 05                   GET_WORK_TIME, 5 bytes
80 0C 00 00  61         00000C80 = 3200, plus 61 = 97: 3297 hundredths, 32.97 s
A3 05                   GET_WORK_DISTANCE, 5 bytes
AE 01 00 00  03         000001AE = 430, plus 3: 433 tenths, 43.3 m
```

The first four bytes move only with whole seconds and whole metres. **Add the fifth**, or
the fraction is lost **[real]**. Inside a proprietary wrapper the same commands return
four bytes, high byte first **[p. 68-70]**.

When the workout has a distance goal, this distance is what **remains** to row, not what
has been rowed. Without a goal, it counts up **[real]**. In the same way, the time counts
down on a time goal **[real]**: `E0 2E 00 00 00` before the first stroke of 2 minutes.

## The workout in progress

`Monitor.progress()` asks everything the public list has on the workout **[p. 55]**, in one
frame:

```text
> F1 1A 07 A0 A3 89 8D 8E 9F CF C4 F2

A0 A3    fine time and distance, as above
89       workout type
8D       workout state: waiting, rowing, resting, ended...
8E       interval type
9F       interval count
CF       rest time, two bytes, low byte first
```

The time, the distance and the workout type have been read on a real monitor **[real]**, the
others not yet **[assumed]**. The document does not give the unit of the rest time: the
library returns the number as it comes.

## Force curve, heartbeats, battery

None of this has been tried on a real monitor **[assumed]**.

`Monitor.force_curve()` reads the forces of the last drive, 16 numbers at a time, until a
block comes back incomplete **[p. 56, 98-100]**. The monitor gives each number once: call it
during the recovery, once per stroke.

```text
> F1 1A 03 6B 01 20 53 F2

6B 01 20    GET_FORCEPLOTDATA, 32 bytes at most
```

The reply always has 33 bytes: how many count, then the numbers, low byte first.
`Monitor.heartbeats()` works in the same way, and `Monitor.machine()` gives the battery level
and the kind of machine. These two are proprietary reads.
