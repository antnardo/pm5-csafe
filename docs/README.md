# CSAFE on the Concept2 PM5: a guide

CSAFE is the language in which a computer talks to a Concept2 monitor: read the
distance, reset, program a workout, change the units on the screen. The official
documents list every command. This guide explains how to use them, with every byte
accounted for, and says what those documents leave out or get wrong.

It is unofficial and has no link with Concept2.

## Contents

1. [Frames](frames.md): start, checksum, stuffing, limits
2. [Commands and replies](commands.md): short, long, wrapped, and how the PM answers
3. [Status and state machine](status.md): the byte that says yes or no
4. [Workouts](workouts.md): two routes, limits, intervals, display units
5. [Over USB](usb.md)
6. [Over Bluetooth](bluetooth.md)
7. [USB or Bluetooth](usb-or-bluetooth.md): the differences side by side
8. [What cost us time](what-cost-us-time.md): symptom, cause, remedy
9. [Errors in the official document](official-document-errors.md)
10. [The simulated monitor](simulator.md): write and test without a rowing machine
11. [Error numbers](errors.md): what `65-1000` on the screen means

In a hurry? Read chapter 8, then the chapter of your transport.

## How sure we are

Each fact carries its proof:

| Mark | Meaning |
| --- | --- |
| **[p. 12]** | written in the official CSAFE document (see [its revision](#official-documents)), on that page |
| **[BLE p. 7]** | written in the official Bluetooth document, revision 1.30 |
| **[real]** | seen by us on a real PM5: firmware 39 or 908 in December 2026, not recorded for what is older |
| **[shared]** | seen on real PM5s by another team, over USB, firmware 506 and 878, autumn 2026. They agreed to its publication; we have not repeated it |
| **[simulator]** | seen by us between our program and a simulated PM5 only |
| **[assumed]** | our reading, or that of another project. Check it on your monitor |

Page numbers are those printed at the foot of the page.

## What is proven

**The Python library has run on firmware 39, on a rower, over USB**: status, identity,
measurements, reset, a workout of the public route read back (distance and time; a calorie
goal by the public route was accepted but not honoured **[real]**), display units,
terminate. **Over Bluetooth**, on firmware 39 too: the same, and seven workouts of the
proprietary route, whose type was read back right each time (distance, time, calories,
repeated distance intervals, variable intervals, just row).
`Monitor.program` and the Arduino library have only run against simulators. The rest of
what we saw on real monitors, we saw with other programs of ours, whose lessons are used
here.

Seen by us on real PM5 monitors, with an earlier program on an ESP32: scanning and connecting over Bluetooth, the rowing
notifications (0x0031, 0x0032, 0x0033, 0x0036), subscribing to the CSAFE reply
characteristic, and the raw frame it holds after a command.

Still known to us only by another team, over USB **[shared]**: the numbers 123, 160, 161
and 384 on the screen, the five entries of a monitor in a HID list, the reply cut in
report 1, the split that survives RESET, the goal refused while OFFLINE. They saw the rest
of the public route before us; we have since seen it too.

**Also seen by us**, on two PM5 (firmware 39 on a rower, over USB and Bluetooth; firmware
908 on a SkiErg, over USB): programming a workout by the public route, changing the
display units while rowing, frames in several writes, replies in several notifications,
bit 7, the states that refuse a reset, the unit of the pace and the fine measurements.

**Refused over USB on the firmware 39 monitor**: programming a workout by the proprietary route,
without a licence, with error 128 on the screen and in the register. Display units and
terminate pass by that same route. **Never seen by us**: what a monitor does with a frame
whose checksum or stuffing is wrong.

Reports from real monitors are the most useful contribution to this project: the bytes
sent, the bytes received, the model and the firmware version.

## Official documents

They belong to Concept2 and are not copied here.

- [PM CSAFE Communication Definition][csafe], 173 pages, linked from the
  [software development page][dev] of Concept2. Its cover says revision 0.34, 17 July
  2025; the foot of its pages still says 0.31. It is the same file
- [PM5 Bluetooth Smart Interface Definition][ble], revision 1.30, 2 March 2022

[csafe]: https://cms.concept2.com/sites/default/files/2026-03/Concept2%20PM%20CSAFE%20Communication%20Definition.pdf
[dev]: https://www.concept2.com/support/software-development
[ble]: https://www.concept2.cn/files/pdf/us/monitors/PM5_BluetoothSmartInterfaceDefinition.pdf
