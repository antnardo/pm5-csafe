# Errors in the official document

This list concerns the [CSAFE document](README.md#official-documents), revision 0.34 of
17 July 2025 (its pages are marked 0.31). We
recomputed the checksum of each of its sample frames. Most are right: a program that
disagrees with one of the frames below is not necessarily at fault.

Nothing here has been submitted to Concept2 yet. "Right" means: consistent with the rules
of the document itself.

## Checksums

| Page | Frame | Printed | Right |
| --- | --- | --- | --- |
| 85 | split alone, `76 07 05 05 80 00 00 01 F4` | `84` | `04` |
| 85 | last reply to the screen poll | `33` | `3B` |
| 86 | reply to the 20:00 workout | `2E` | `AF`, or `2F` with bit 7 at 0 |
| 87 | reply to the predefined workout | `24` | `A5`, or `25` with bit 7 at 0 |
| 92 | 2:00 intervals, 30 s of rest | `0A` | `B0` |
| 96 | variable intervals | `C6` | `09` |
| 98 | terminate, `76 04 13 02 01 02` | `62` | `60` |

The last one, corrected:

```text
F1 76 04 13 02 01 02 60 F2
```

## Tables and bytes that disagree

| Page | What | Remark |
| --- | --- | --- |
| 86 | reply to the fixed distance | shows an empty wrapper, `1A 00`; the time workout on the same page names the split inside |
| 88 | title of the 2000 m example | says 500 m splits, the bytes say 400 m |
| 89 | time example | the split is labelled 400 m, it is 4:00 |
| 92 | calorie intervals | rest `3C` in the table, `0C` in the frame |
| 93 | watt-minute intervals | `FA` and `3C` in the table, `19` and `0C` in the frame |
| 97 | variable intervals, undefined rest | `46` in the table, `8F` in the frame, which is right |
| 77 | identifier of a watt-minute duration | `60` here, `C0` on pages 68, 90 and 104 |

## Statements to correct

**The status byte goes up to `FF`, not `7F`** (page 11, table 8). Bit 7 is part of it, as
table 9 of the same page says. A program that refuses a status above `7F` refuses one
reply in two.

**An acknowledgement has no byte count** (page 11). The table gives each answer a byte
count of one or more. All samples, from page 85 to 98, acknowledge a write by its code
alone. We follow the samples.

**READY is 1, FINISHED is 7** (pages 63 and 64, figures 8 and 9). The figures show READY with
the status `07` or `87`, and FINISHED with `06`. By table 9, `7` is FINISHED and `6` is
PAUSED. We follow the table, like the samples of pages 85 to 98.

**The reply to a write names the command** (page 63, figure 8). The figure shows the status
alone, page 86 shows the codes. The library accepts both.

**To read an error by the public route, use GET_ERROR_VALUE, `C9`** (page 55). Page 50
sends the reader to GetErrorType, `C8`, which exists only in the proprietary list of
page 73.

**Force curve through `1A`** (page 98). The sample reads the stroke state (`BF`) in the
public wrapper, while the public list of page 55 does not have it. Use a proprietary
wrapper.

**Conversion formulas** (page 118). The formulas that split a number in bytes subtract the
wrong terms. The worked examples beside them are right.

**Speed in `0032`** (page 18) refers to a command that page 52 gives as not implemented.
The value itself is in millimetres per second.

**Force** (page 21): the maximum is printed in metres. It is a force, in tenths of a pound.

**Public writes are not acknowledged one by one** (pages 86 to 89). The samples answer
`21 1A 01 05 24` to a goal, a split and a program. Our two monitors answer `1A 00`
**[real]**.

## What the documents do not say

- That `0022` accepts a subscription. It does **[real]**: both documents give it as
  readable only.
- That a frame may exceed 20 bytes over Bluetooth, and how to cut it. "Up to 20 bytes"
  is about one packet.
- That the Bluetooth reply is a complete frame, with its flags and checksum. It is
  **[real]**.
- That RESET is refused during a workout **[real]**. It is absent from figure 7.
- The unit of GET_PACE: seconds per kilometre, code `39` **[real]**.
- What a refused frame returns: the status, and what was answered before the command
  refused **[real]**.
- That the split outlives the workout **[real]**, RESET included **[shared]**.
- That the fine distance counts down on a distance goal, and the fine time on a time goal
  **[real]**.

In the Bluetooth document, page 12 gives the rowing service the name of the control
service constant, and page 15 gives an average in calories where page 27 has calories per
hour.
