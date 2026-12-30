# USB or Bluetooth

The frames are the same. Everything around them differs.

| | USB | Bluetooth |
| --- | --- | --- |
| Monitors | PM3, PM4, PM5 | PM5 |
| One exchange | 4 to 13 ms **[real]** | about 195 ms from a Mac **[real]** |
| Finding it | vendor number `17A4` | name `PM5` and serial number |
| To do on the monitor | nothing | open the Connect screen |
| Connections | one program | one **[assumed]** |
| Packet | a report of 20, 62, 120 or 500 bytes | 20 bytes |
| Longest frame, 120 bytes | one report 2 | six writes |
| A reply arrives | as a report, in a queue | as notifications, or in a box that keeps the last one |
| Trap when reading | an old reply waits in the queue | the previous reply is still in the box |
| How to recognise yours | empty the queue first, compare codes | bit 7, compare codes |
| Measurements | ask each time | the PM5 sends them, every 100 ms to 1 s |
| Public commands | yes | yes |
| Proprietary commands | limited without authentication **[p. 7-8]** | yes **[p. 7-8]** |
| Distance and time | yes, public route | yes, both routes |
| Calories | public route accepted but not honoured on firmware 39 **[real]** | proprietary route |
| Intervals | not without authentication **[real]** | yes |
| Display units | yes **[real]** | yes |
| Range | the cable | a room, shared with everyone's phones |
| Python | `hidapi` | `bleak` |
| ESP32 | USB host needed, not in this library | yes |

**Choose Bluetooth** to follow measurements, program intervals, or work from an ESP32.

**Choose USB** when a lost exchange is a problem, when many monitors share a room, or
when a phone must keep the Bluetooth connection.
