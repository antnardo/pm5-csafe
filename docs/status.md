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

Reading does not erase it: with firmware 39 and 908 it kept the first error **[real]**.
Another monitor erased it **[shared]**, so do not count on either. Page 55 says so for the
PM3 only, when it does not show errors on its screen. See [error numbers](errors.md).

## Bit 7

Bit 7 changes with each frame the PM processes **[p. 11]**. A real PM5 is more precise
**[real]**: it does not move on a refusal, and it is always 1 after RESET. It is the only thing in a
bare status that tells a new reply from the previous one. Over Bluetooth, where a reply
is read from a box that keeps the last one, everything depends on it: see
[a reply that is the previous one](what-cost-us-time.md#the-reply-read-is-the-previous-one).

## The state machine

Figure 7 **[p. 49]** says nothing of RESET, of a way out of OFFLINE by command, or of a
lost link. This diagram adds what we saw on two PM5, firmware 39 and 908.

- **Plain line**: in the document, and seen **[real]**.
- **Thick line**: seen **[real]**, not in the document.
- **Dotted line**: in the document, never seen by us **[p. 48-50]**.

```mermaid
flowchart TD
    READY([READY 1])
    IDLE([IDLE 2])
    HAVE_ID([HAVE_ID 3])
    IN_USE([IN_USE 5])
    PAUSED([PAUSED 6])
    FINISHED([FINISHED 7])
    MANUAL([MANUAL 8])
    OFFLINE([OFFLINE 9])

    READY -->|"goal + GO_IN_USE"| IN_USE
    READY -->|"GOIDLE"| IDLE
    READY -->|"rowing without a goal"| OFFLINE
    OFFLINE ==>|"terminate 76 04 13 02 01 02"| READY
    OFFLINE -.->|"Menu"| READY
    IDLE ==>|"RESET"| READY
    IDLE -.->|"an ID or GO_HAVE_ID"| HAVE_ID
    IDLE -.->|"GOINUSE"| IN_USE
    IDLE -.->|"rowing without an ID"| MANUAL
    MANUAL -.->|"Menu or 220 s"| IDLE
    HAVE_ID -.->|"GOINUSE"| IN_USE
    HAVE_ID -.->|"GO_IDLE, bad ID or 10 s"| IDLE
    IN_USE -->|"6 s without a stroke, 220 s if never begun"| PAUSED
    PAUSED -->|"a stroke"| IN_USE
    IN_USE -->|"goal reached or GO_FINISHED"| FINISHED
    PAUSED -->|"GOFINISHED"| FINISHED
    PAUSED -.->|"220 s"| FINISHED
    IN_USE ==>|"link lost while rowing"| OFFLINE
    FINISHED ==>|"RESET"| READY
    FINISHED -->|"GOIDLE"| IDLE
    FINISHED -.->|"220 s"| READY
```

What each command gives **[real]**; a question mark means never tried:

| State | RESET | GO_IDLE | GO_FINISHED | Goal + GO_IN_USE |
| --- | --- | --- | --- | --- |
| READY | stays READY | IDLE | refused | IN_USE |
| IDLE | READY | ? | refused | ? |
| IN_USE | refused, see below | refused | FINISHED | ? |
| PAUSED | ? | ? | FINISHED | ? |
| FINISHED | READY | IDLE | ? | ? |
| OFFLINE | refused | refused | refused | refused **[shared]** |

What the diagram does not show:

- **Our reset** is GO_FINISHED, whose verdict is ignored, then RESET, whose verdict counts.
  It works from every state seen but OFFLINE.
- **RESET during a workout** was refused while someone rowed. Before the first stroke it
  was accepted three times out of eight: do not rely on it.
- **PAUSED comes at two speeds**: 6 s without a stroke once the workout has begun, 220 s if
  it never began. A monitor that kept the metres of the last workout believes it has begun.
- **Terminate** is accepted at once, but READY comes 0.2 to 2 s later. If the flywheel still
  turns, OFFLINE comes back within 1 to 3 s.
- **A link lost while rowing** changes nothing on the screen, and the workout goes on. When
  the link is back, the state is OFFLINE, sometimes after 2 s of READY.
- **GO_IDLE** makes the screen ask for a user ID. RESET clears it.
- **Menu during a workout**: figure 7 leads to FINISHED, table 17 to READY **[p. 49-50]**.
  Not checked.
