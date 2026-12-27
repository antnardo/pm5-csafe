"""Program intervals: the proprietary route, so Bluetooth, or USB with a licence.

500 m, 30 s of rest, again and again:
> F1 76 15 01 01 07 03 05 80 00 00 01 F4 04 02 00 1E 14 01 01 13 02 01 01 0A F2
     76 15                      proprietary wrapper, 21 bytes inside
     01 01 07                   workout type 7: distance intervals
     03 05 80 00 00 01 F4       duration: distance (80), 01F4 = 500. HIGH byte first
     04 02 00 1E                rest: 001E = 30 s
     14 01 01                   configure the workout
     13 02 01 01                workout screen (01), prepare to row (01)
"""

from _common import link
from pm5_csafe import Goal, Interval, Monitor
from pm5_csafe.workouts import intervals, variable_intervals

same = intervals(Interval(Goal.DISTANCE, 500, rest=30))
pyramid = variable_intervals(
    [Interval(Goal.DISTANCE, metres, rest=60) for metres in (250, 500, 750, 1000, 750, 500, 250)]
)

with link(__doc__) as erg:
    monitor = Monitor(erg)
    monitor.start(same)
    monitor.terminate()
    print(f"the pyramid takes {len(pyramid)} frames")
    monitor.start(pyramid)
