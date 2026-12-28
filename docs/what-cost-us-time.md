# What cost us time

Each section is a fault met while writing programs for the PM5: what we saw, why, and
what to do. The mark says where: **[real]** monitor, **[simulator]**, or **[shared]**, on
the real monitors of another team. Marks are
explained in the [index](README.md#how-sure-we-are).

## "Sent" is not "obeyed"

**Symptom.** The program says that the reset was done. The monitor has not moved.

**Cause.** Our first reset wrote `F1 81 81 F2`, waited 10 ms and declared success. Nobody
read the reply. That much is certain, it was in our code; that the PM5 refused those resets
is our explanation **[assumed]**. A successful Bluetooth write only means that the radio delivered the
bytes: the PM5 can still refuse them. The two replies differ by one bit **[p. 11]**:

```text
< F1 81 81 F2      accepted
< F1 91 91 F2      rejected
```

**Remedy.** Read the reply, and check bits 5-4 of the status, for every frame. Report
three outcomes, not two: accepted, refused, no reply.

## The read returns nothing

**Symptom.** With ArduinoBLE, `valueUpdated()` stays false after a command. No reply,
apparently.

**Cause.** The reply was there, in the value of `0022` **[real]**. `valueUpdated()` only
speaks of notifications, which may not come. The documents describe `0022` as a
characteristic to read, not one that notifies.

**Remedy.** Subscribe, because it is faster, but do not depend on it: when nothing has
come after 100 ms, read `0022`. The value is the raw frame:

```text
F1 81 81 F2        byte 0 is the start flag, the status is byte 1
```

## The reply read is the previous one

**Symptom.** A reset reported as refused, at random, on a monitor that did reset.

**Cause.** The reset is two frames. Outside a workout, the first one has nothing to end:
a real monitor refuses it **[real]**.

```text
> F1 86 86 F2      GO_FINISHED
< F1 B1 B1 F2      not ready: no workout to end
> F1 81 81 F2      RESET
< F1 B1 B1 F2      read again! This is still the reply to GO_FINISHED
```

Two mechanisms lead there **[simulator]**. `0022` keeps its last value until the PM5
writes a new one, so a quick read sees the old one. And in ArduinoBLE, `readValue()` does
not ask the PM5 while a received notification has not been read: it returns the copy in
memory.

**Remedy.** Bit 7, with the [rule of a real PM5](bluetooth.md): a refusal keeps it, RESET
sets it, any other accepted frame changes it. And subscribe rather than read again. A longer
`delay()` makes the fault rarer, which is worse.

## Reset refused, for good this time

**Symptom.** The reset works on the bench. In a real session, as soon as someone has
rowed, it is refused.

**Cause.** RESET is refused while a workout is in progress **[real]**. On the bench,
nobody rows, and the monitor is always in READY.

**Remedy.** GO_FINISHED first. Outside a workout it is refused, without effect: ignore
that verdict, and only that one.

```text
> F1 86 86 F2      accepted during a workout, refused otherwise
> F1 81 81 F2      must be accepted
```

If RESET is still refused, look at the state. `9` is OFFLINE: someone rows without a
programmed workout. Menu gets the monitor back, or
[terminate](#every-order-refused-and-nobody-can-press-menu).

## A goal refused because of yesterday's split

**Symptom.** A 200 m goal is refused. The same frame was accepted the day before.

**Cause.** The monitor keeps the split of the last workout, and refuses any shorter goal,
with error 65 **[real]**. The refusal is a bare status: nothing in it names the split.

```text
> F1 21 03 C8 00 24 24 02 00 00 E8 F2      200 m, no split
< F1 91 91 F2                              refused
> F1 1A 01 C9 D2 F2                        why?
< F1 01 1A 04 C9 02 41 00 95 F2            0041 = 65: the split
```

**Remedy.** Send a split with every goal, not longer than the goal. After any refusal,
read the error.

## A split before the goal, refused

**Symptom.** A time goal is refused although its split was accepted just before.

**Cause.** Sent in a frame of its own, the split is judged against the *previous* goal
**[real]**: 2 minutes after 500 m, refused each time. Distance after distance passes.

**Remedy.** Goal, then split, then program, in one frame. Accepted each time.

## The new goal starts with the old metres

**Symptom.** Someone has rowed 23 s. A 60 s goal is accepted, and shows 37 s.

**Cause.** The first workout programmed after rowing may keep the old count **[real]**, on
both our monitors. RESET does not clear it.

**Remedy.** Read the goal back half a second later. If it is wrong, program it again,
the same way: the second one was right each time.

## Every order refused, and nobody can press Menu

**Symptom.** State 9, OFFLINE: someone rowed before the workout was programmed. GO_FINISHED
and RESET are refused. Losing the link during a workout leads there too.

**Remedy.** Terminate, `76 04 13 02 01 02`, then ask the status until it leaves 9: up to
2 s **[real]**. If the flywheel still turns, a new free session opens at once.

## A late reply shifts all the following ones

**Symptom.** After one silence, every answer belongs to the question before. A refusal is
charged to the wrong command.

**Cause.** The reply was late, not lost **[simulator]**. It is accepted as the answer to the next
question, whose own reply waits for the one after. Bit 7 does not help here: after a
silence, was the frame lost, or only its reply? Bit 7 has changed in one case and not
in the other.

**Remedy.** On USB, empty the queue before each question. Over Bluetooth, ask first
something harmless whose answer carries its name, and wait for that name:

```text
> F1 81 81 F2                      RESET, no reply in time
> F1 91 91 F2                      GET_VERSION, the probe
< F1 01 01 F2                      late reply to RESET: no 91 in it, dropped
< F1 81 91 07 16 02 05 00 00 00 00 06 F2    here is 91: bit 7 is known again
```

A refusal has no name in it. During the probe, it proves nothing either.

## Twenty bytes, but of what

**Symptom.** Short commands work. Workouts do nothing, or the end of a reply is missing.

**Cause.** The document says "up to 20 bytes". That is the size of one *write*, not of a
frame, which holds up to 120. We had limited frames to 20 bytes, then sent workouts of
21 or 29. In the other direction, a reply longer than 20 bytes came in several
notifications **[simulator]**, and the program read the first one:

```text
< F1 01 91 07 16 02 05 00 00 00 00 94 09 34 33 30 30 30 30 30      20 bytes, damaged alone
< 30 30 2C F2                                                       the rest
```

**Remedy.** Cut the stuffed frame every 20 bytes, and join what you receive until `F2`.
Never look at a piece by itself: only a complete frame has a checksum.

## The second notification erases the first

**Symptom.** On the ESP32, a long reply can lose its beginning, now and then. We found it
by reading and reproduced it **[simulator]**; we have not seen it on a real monitor.

**Cause.** ArduinoBLE 2.1.0 keeps one value per characteristic: this is in its source. If both notifications arrive
between two passes of `loop()`, only the second remains.

**Remedy.** Do not poll `valueUpdated()`. Give the characteristic a `BLEUpdated` handler,
called for each notification, and collect the bytes there.

## Some distances are refused, and no one sees why

**Symptom.** 8000 m works, 8100 m is refused. So is 8600 m.

**Cause.** The checksum was not stuffed. 8100 m with 500 m splits:

```text
damaged: F1 21 03 A4 1F 24 1A 07 05 05 80 F4 01 00 00 24 02 00 00 F3 F2
right:   F1 21 03 A4 1F 24 1A 07 05 05 80 F4 01 00 00 24 02 00 00 F3 03 F2
```

`F2` is the end and `F3` announces a stuffed byte: inside, neither can travel as it is.
With the default splits of this library, 764 of the 49,901 distances from 100 to 50,000 m
have such a checksum. Our simulator made the mistake when reading, and refused about as
many **[simulator]**.

**Remedy.** Stuff the checksum like the rest, `F3 03` here. And test *all* the distances
against an independent decoder: a few round numbers prove nothing.

## A green test that proved nothing

**Symptom.** 18 checks out of 18 passed, workouts included. The simulator had not accepted a
single workout **[simulator]**.

**Cause.** The simulator cut the goal at its first zero byte and refused the frame. The
program then tried its fallback, GO_IDLE and GO_IN_USE, which brought the state IN_USE. The
test looked at the state only.

**Remedy.** Check what you asked for, not a consequence that has other causes: the verdict
of the goal frame, then the goal read back. Test against bytes that come from elsewhere. The vectors of this project take
the sample frames of the official document, once
[their checksums have been verified](official-document-errors.md). And break the code on
purpose, once, to see each test fail.

## An acknowledgement has no length

**Symptom.** After a write, the reading that follows in the same reply disappears.

**Cause.** Reads return code, *byte count*, data. Writes return their code alone
**[p. 85-98]**, seen for the proprietary ones **[real]**, or nothing at all on our monitors for the public ones **[real]**. A
parser that always expects a count swallows what follows:

```text
< F1 85 24 A1 03 D0 07 24 F3 00 F2

85              status: IN_USE
24              SET_PROGRAM: done. NOT followed by a byte count
A1 03 D0 07 24  distance: 2000 m
```

Read with a count, `24 A1` announces 161 bytes, and the distance is lost.

**Remedy.** In a reply, a code below `80` stands alone, unless it is a wrapper.

## A distance that starts the workout

**Symptom.** Programming 133 m puts the simulator in the state IN_USE. 134 m ends the
workout **[simulator]**.

**Cause.** 133 is `85` in hexadecimal, and the parser looked for commands in every byte.

```text
F1 21 03 85 00 24 83 F2      85 is data here, not GO_IN_USE
```

**Remedy.** Walk through the frame: code, count, skip the data, next code. The same goes
for `memchr` or a search for `81` "to see if there is a reset".

## Zeros cut the frame

**Symptom.** Frames that carry a goal arrive truncated.

**Cause.** They contain zero bytes, and the program handled them as C strings: `strlen()`
and `c_str()` stop at the first zero **[simulator]**.

**Remedy.** Always a pointer *and* a length: `getData()` and `getLength()` in the ESP32
Bluetooth library.

## The same frame twice

**Symptom.** One command, two replies; or a second identical command without any reply.

**Cause.** A resend, by the program or below it, delivers a frame twice. To protect
itself, our simulator dropped an identical frame received within 100 ms, *without
answering*: the program that legitimately asked GET_STATUS twice saw a silence
**[simulator]**. We do not know what a real monitor does.

**Remedy.** Do not resend blindly. If a reply is late, probe as above. Make commands
that can be repeated safely: "goal = 2000 m" can, "next interval" cannot.

## The workout is programmed, the screen has not changed

**Symptom.** Everything is accepted, and the monitor still shows its menu.

**Cause.** One of these:

- **RESET programs nothing** and shows nothing. It only cleans up.
- **SET_PROGRAM does not start.** GO_IN_USE must follow **[p. 63]**.
- On the proprietary route, the last command is missing: `13 02 01 01`.
- **Impatience.** The reply to a screen command comes at once, the screen later, up to a
  second **[p. 65]**. After GO_IN_USE, the old goal stays about a second **[real]**.
- **Someone was rowing.** The monitor is OFFLINE. It refuses RESET and the state orders
  **[real]**, and the program too **[shared]**.
- The frame was refused as a whole, because of the split, and nobody read the status.

**Remedy.** Check the *state* after GO_IN_USE, not only the verdict: it must be IN_USE,
`05` or `85`. Then wait a second before judging the screen.

## 427 metres instead of 500

**Symptom.** 500 m are programmed, everything is accepted, and the monitor shows 427 m.

**Cause.** Two facts together **[real]**, though this case is another team's **[shared]**.
On a distance goal the monitor counts down, so the distance it gives is what remains. And
a session already started had left its 73 m.

**Remedy.** Before the first stroke, read the fine distance and compare it with the goal.
Do not take it for the distance rowed.

## Hundredths that jump

**Symptom.** The time read through `1A A0` moves by whole seconds, in hundredths.

**Cause.** The answer has five bytes, and the program read four. The fifth holds the
fraction **[real]**: `80 0C 00 00 61` is 3200 + 97, 32.97 s.

**Remedy.** Add the fifth byte. The proprietary wrapper has only four, and in the other
order.

## The right code in the wrong place

**Symptom.** "Prepare to row" is accepted without effect.

**Cause.** `13 01 AA`, sent alone in a frame. Outside a wrapper, `13` is SET_TIMEOUT **[p. 53]**. Inside
`76`, it is SET_SCREEN_STATE **[p. 78]**, and it takes two bytes, a screen type and a value:

```text
F1 76 04 13 02 01 01 63 F2
```

**Remedy.** Write the wrapper and its contents together, never one by one.

## Units that change with the command

**Symptom.** Splits a hundred times too short, paces twice too slow, 5 km goals.

**Cause.** No unit holds for the whole protocol:

| Value | Unit | Order of bytes |
| --- | --- | --- |
| Time goal, `20` | hours, minutes, seconds | |
| Split, `1A 05` | hundredths of a second, or metres | low first |
| Duration, `76 03` | hundredths of a second, or metres | **high first** |
| Rest, `76 04` | seconds | high first |
| Pace, `A6` | seconds per kilometre **[real]** | low first |
| Pace, `0032` | hundredths of a second per 500 m | low first |
| Distance, `A1` | metres | low first |
| Distance, `0031` | tenths of a metre | low first |

**Remedy.** Convert at the edge, once, and use one unit inside your program.

## USB: the device is there and cannot be opened

**Symptom.** On macOS, `pyusb` sees the PM5 and cannot claim it. Elsewhere, a program
written for one PM5 does not find another.

**Cause.** The system holds HID devices, and libusb cannot take them **[assumed]**. As for
the second symptom, the program compared the product number, which differs between
monitors: at least `0001`, `0003`, `000A` and `005F` exist.

**Remedy.** `hidapi`, and the vendor number `17A4` alone. Then merge the entries that
share a serial number: a single PM5 gives five **[shared]**.

## Bluetooth on macOS

**Symptom.** The program dies without a message, exit code 134: seen on our
computer, before any monitor was reached. Or it no longer finds a
monitor whose address was carefully noted on another computer.

**Cause.** The terminal does not have the Bluetooth permission, and the system kills the
program. And macOS replaces addresses by identifiers of its own, different on each
computer.

**Remedy.** Grant the permission to the terminal. Look for the name, not for the address.
