# Error numbers

A PM shows an error on its screen as two numbers: `65-1000` is error **65**, met on screen
**1000**. The second number only says where the PM was. A program reads the first one with
GET_ERROR_VALUE, after a refusal: see [status](status.md).

To explain one, or list them all:

```bash
python -m pm5_csafe --error 65-1000
python -m pm5_csafe --error
```

```text
65: the split does not suit the workout (on screen 1000)
```

The numbers and their meaning come from appendix D of the
[official document](README.md#official-documents), from page 122, in our own words. It
lists several hundred: the others concern the inside of the monitor. The last column says
which ones were met on a real monitor, with the [usual marks](README.md#how-sure-we-are).

| Number | Meaning | What to do | Met |
| --- | --- | --- | --- |
| 4 | a button is stuck, or was held down at start-up | Release the buttons. If it stays, water or corrosion | |
| 50 | wrong drag factor | | |
| 51 | wrong drag factor | | |
| 52 | wrong drag factor | | |
| 53 | wrong drag factor | | |
| 54 | wrong drag factor | | |
| 64 | the workout duration is out of limits | 100 m or 20 s at least | **[real]** |
| 65 | the split does not suit the workout | Splits of 100 m or 20 s at least, 50 of them at most, no longer than the goal. Send one with every goal | **[real]** |
| 66 | the rest duration is out of limits | 9:55 at most | |
| 67 | wrong number of intervals | | |
| 68 | unknown workout type | | |
| 121 | invalid command | | |
| 123 | frame for another address | Check the addresses of the extended frame | **[shared]** |
| 128 | command that needs an authorisation | Use the public route: [workouts](workouts.md) | **[real]** |
| 129 | command refused | | |
| 160 | wrong byte stuffing | Escape `F0` to `F3`, checksum included: [frames](frames.md) | **[shared]** |
| 161 | wrong checksum | XOR of the contents, before stuffing: [frames](frames.md) | **[shared]** |
| 164 | short command not understood | | |
| 165 | long command not understood | | |
| 166 | frame too long | 120 bytes at most | |
| 380 | invalid command | | |
| 381 | wrong workout number | SET_PROGRAM takes 0, or a stored workout 1 to 10: [workouts](workouts.md#loading-a-stored-workout) | **[real]** |
| 383 | wrong kind of frame | | |
| 384 | wrong frame size | Check the length of the frame | **[shared]** |
| 1700 | race: wrong workout type | | |
| 1701 | race: wrong settings | | |
| 1702 | race: a flywheel is still turning | Wait until the wheels stop | |
