# Status and state machine

## The status byte

Every reply starts with it. Example, `91`:

```text
91 = 1 0 01 0001   in binary: 1001 0001

bit 7      1      changes with each accepted frame
bit 6      0      unused
bits 5-4   01     verdict on the frame: REJECTED
bits 3-0   0001   state of the monitor: READY
```

| Bits 5-4, in binary | `status & 0x30` | Verdict |
| --- | --- | --- |
| 00 | `00` | accepted |
| 01 | `10` | rejected: understood, but not possible |
| 10 | `20` | bad: not understood |
| 11 | `30` | not ready |

| Bits 3-0 | State | Meaning |
| --- | --- | --- |
| 0 | ERROR | |
| 1 | READY | main screen, waiting |
| 2 | IDLE | taken by a program, nobody identified |
| 3 | HAVE_ID | someone is identified |
| 5 | IN_USE | workout in progress |
| 6 | PAUSED | nobody has rowed for a while |
| 7 | FINISHED | workout over, results available |
| 8 | MANUAL | |
| 9 | OFFLINE | someone rows without a program's consent |

Both tables are **[p. 11]**.

## Three habits

**Read the verdict of every reply.** `F1 81 81 F2` is a success, `F1 91 91 F2` is a
refusal, and they look alike.

**Do not confuse silence and refusal.** Silence: the frame, or its reply, was lost, and
the command may have been obeyed. Refusal: the PM received it and said no.

**Ask why.** After a refusal, GET_ERROR_VALUE names the cause **[p. 50, p. 55]**:

```text
> F1 1A 01 C9 D2 F2
< F1 81 1A 04 C9 02 41 00 15 F2

81              status
1A 04           public wrapper, 4 bytes inside
C9 02           answer to GET_ERROR_VALUE, 2 bytes
41 00           0041 = 65, low byte first: the split does not suit the workout
15              checksum
```

Reading erased it on one monitor **[shared]**, not on ours, a PM5 with firmware 39 or 908,
where it kept the first error **[real]**. Page 55 says so for the PM3 only, when it
does not show errors on its screen. Appendix D, from page 122, lists the error numbers.

## Bit 7

Bit 7 changes with each frame the PM processes **[p. 11]**. A real PM5 is more precise
**[real]**: it does not move on a refusal, and it is always 1 after RESET. It is the only thing in a
bare status that tells a new reply from the previous one. Over Bluetooth, where a reply
is read from a box that keeps the last one, everything depends on it: see
[a reply that is the previous one](what-cost-us-time.md#the-reply-read-is-the-previous-one).

## The state machine

The essential part of figure 7 **[p. 49]**, in our words:

| From | To | How |
| --- | --- | --- |
| READY | IDLE | GO_IDLE |
| READY | IN_USE | GO_IN_USE |
| READY | OFFLINE | someone starts a workout on the monitor |
| IDLE | HAVE_ID, IN_USE | GO_HAVE_ID, GO_IN_USE |
| IN_USE | PAUSED | 6 s without a stroke |
| PAUSED | IN_USE | a stroke |
| IN_USE, PAUSED | FINISHED | GO_FINISHED, or the end of the workout |
| FINISHED | IDLE | GO_IDLE |
| FINISHED | READY | time limit |
| OFFLINE | READY | the workout ends and the user goes back to the menu |

Three consequences:

- **OFFLINE has no time limit** and no arrow for a command to leave it. The monitor
  ignores the program: a goal is refused, GO_IN_USE changes nothing. Only Menu, on the
  monitor, gets out of it **[shared]**. Show that instruction to the user.
- **RESET is refused during a workout**, and GO_FINISHED is refused, without effect,
  outside one **[shared]**. The figure does not mention RESET. Hence our reset:
  GO_FINISHED, whose verdict is ignored, then RESET, whose verdict counts.
- Time limits: 10 s in HAVE_ID, 220 s in PAUSED and FINISHED **[p. 48-49]**.
