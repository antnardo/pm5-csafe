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
| USB | yes | limited without a licence **[p. 7-8]** |
| Bluetooth | yes | yes **[p. 7-8]** |

500 m as a split, in both:

```text
1A 07  05 05 80 F4 01 00 00     public: 000001F4 written F4 01 00 00
76 07  05 05 80 00 00 01 F4     proprietary: 000001F4 written 00 00 01 F4
```

The document asks programs to use either the public or the proprietary set, not both at
once **[p. 7, p. 84]**. It also presents the proprietary set as available under a
licensing agreement **[p. 65]**: read that page before you ship a product.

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

**A write** returns its code alone, with *no* byte count **[p. 85-98]**:

```text
> F1 21 03 D0 07 24 1A 07 05 05 80 F4 01 00 00 24 02 00 00 9F F2
< F1 81 21 1A 01 05 24 9A F2

81              status
21              distance goal: done
1A 01           public wrapper, 1 byte inside
05              split: done
24              SET_PROGRAM: done
9A              checksum
```

This is the trap of the format: the table on page 11 promises a byte count after every
code, and a parser that believes it reads `21 1A` as "26 bytes follow". The rule we use:
a code below `80` is an acknowledgement and stands alone, except a wrapper, which has a
byte count.

**A state command** (`81` to `88`), GET_STATUS and a refusal return the status alone
**[p. 63]**, for refusals **[assumed]**.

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
| `1A` + `C9` | GET_ERROR_VALUE | 2 bytes: why the last frame was refused |

The complete list is on pages 51 to 55 of the official document.

## Units

The document shows `21` for kilometres and `58` for watts **[p. 86]**. `24` for metres
comes from other projects, and is what this library sends **[assumed]**.

GET_PACE is in seconds per **kilometre**, not per 500 m: the document does not say it,
the source of ErgCompetePM does **[assumed]**. 2:00 per 500 m arrives as 240. The
Bluetooth notification 0x0032, on the contrary, is in hundredths of a second per 500 m
**[p. 18]**.

To check a pace against a power: `watts = 2.8 / pace³`, with the pace in seconds per
metre **[p. 117]**. At 2:00 per 500 m, pace = 0.24 and the power is 203 W.
