# Frames

A frame is a sentence: it starts with `F1`, ends with `F2`, and carries one or more
commands and a checksum between the two.

```text
F1 91 94 05 F2

F1        start
91        first command, GET_VERSION
94        second command, GET_SERIAL
05        checksum
F2        stop
```

## Checksum

The checksum is the XOR of the contents, that is, of everything between the start and
the checksum itself: `91 XOR 94 = 05`. It is computed before stuffing when sending, and
after unstuffing when receiving **[p. 10]**.

A frame of one short command therefore repeats it: RESET is `F1 81 81 F2`.

## Stuffing

`F0` to `F3` are reserved: they mark the frame. When one of them appears inside, it
travels as two bytes, `F3` and its last two bits **[p. 9]**:

| Byte | Travels as |
| --- | --- |
| `F0` | `F3 00` |
| `F1` | `F3 01` |
| `F2` | `F3 02` |
| `F3` | `F3 03` |

This applies to **the checksum too**. A distance of 244 m shows it:

```text
F1 21 03 F4 00 24 F3 02 F2

F1              start
21 03           SET_DISTANCE_GOAL, 3 bytes of data
F4 00 24        00F4 = 244, low byte first, in metres (24)
F3 02           checksum F2, stuffed
F2              stop
```

240 m stuffs a data byte instead. The checksum counts the original `F0`, and the byte
count stays 3:

```text
F1 21 03 F3 00 00 24 F6 F2
```

So the receiver works in this order: find `F2`, unstuff, check, and only then read byte
counts. A checksum error may come from a byte that has nothing special about it: about
one distance in 64 produces a reserved checksum.

A PM5 shows on its own screen that it received a malformed frame: code 160 for the
stuffing, 161 for the checksum, 384 for the size, 123 for the address **[shared]**. Look
at it while you test, even if everything seems to work. Turning the monitor off and on
clears it.

## Length

A frame holds at most 120 bytes, stuffing and both flags included **[p. 10]**. Test the
size *after* stuffing: 59 bytes can double.

A command is never cut between two frames **[p. 10]**. When a list of commands is too
long, close the frame between two commands and open another. For wrapped commands, open
the wrapper again too. `variable_intervals` (Python) and `VariableIntervals` (C++) do so.

## Extended frames

A frame can carry addresses, for buses where several monitors listen:

```text
F0 FD 00 80 80 F2

F0        start of an extended frame
FD        destination: any secondary, the default
00        source: the host
80        GET_STATUS
80        checksum, without the addresses
F2        stop
```

The checksum ignores the addresses **[p. 10] [shared]**, but stuffing applies to them. `FF` is
the broadcast address, `FE` is reserved **[p. 9]**. On USB and Bluetooth there is one
monitor at the other end, and the standard frame is enough.

## Lost and damaged frames

There is no acknowledgement at this level. A receiver drops a damaged frame without a
word and waits for the next start **[p. 10]**. Silence is therefore a normal event: a
program needs a time limit, and a rule for what follows (see
[late replies](what-cost-us-time.md#a-late-reply-shifts-all-the-following-ones)).

Leave 50 ms between two frames when the first one got no reply. After a reply, the next
frame can leave at once **[p. 12]**.

## In code

```python
from pm5_csafe import decode, encode

encode(bytes.fromhex("91 94")).hex(" ")            # 'f1 91 94 05 f2'
decode(bytes.fromhex("F1 81 81 F2")).contents      # b'\x81'
```

```cpp
const uint8_t contents[] = {0x91, 0x94};
uint8_t frame[pm5::MAX_FRAME];
size_t size = pm5::encode(contents, sizeof(contents), frame, sizeof(frame));  // 5
```

To see any frame explained:

```bash
python -m pm5_csafe F1 21 03 F4 00 24 F3 02 F2
```
