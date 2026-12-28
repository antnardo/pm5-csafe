"""Read the state, the identity and the measurements.

> F1 80 80 F2
     80  GET_STATUS, a command of one byte: it is also its own checksum
< F1 89 89 F2
     89  status: bit 7 = 1, frame accepted, state 9 = OFFLINE: someone rowed, and no
         program had asked for it. The measurements can be read all the same

> F1 A0 A1 A3 A6 A7 B4 B0 A7 F2
     A0 time, A1 distance, A3 calories, A6 pace, A7 cadence, B4 power,
     B0 heart rate, then the checksum, which happens to be A7

In the reply each code is followed by a byte count and its data, low byte first:
A1 03 F4 01 24    3 bytes: 01F4 = 500, in metres (24)
A6 03 F0 00 39    00F0 = 240 seconds per KILOMETRE (39), so 2:00 per 500 m
"""

from _common import link
from pm5_csafe import Monitor
from pm5_csafe.fake import FakePm5

simulated = FakePm5()
simulated.row(seconds=120, metres=500)

with link(__doc__, simulated) as erg:
    monitor = Monitor(erg)
    status = monitor.status()
    print(status.state.name, status.previous.name)
    print(monitor.identity())
    print(monitor.measurements())
