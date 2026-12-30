"""Program 2000 m with 500 m splits by the public route, on USB or Bluetooth.

> F1 21 03 D0 07 24 1A 07 05 05 80 F4 01 00 00 24 02 00 00 9F F2
     21 03 D0 07 24          distance goal: 07D0 = 2000, in metres (24)
     1A 07                   public wrapper, 7 bytes inside
     05 05 80 F4 01 00 00    split: distance (80), 01F4 = 500, low byte first
     24 02 00 00             SET_PROGRAM: take what was just configured
> F1 85 85 F2                GO_IN_USE: show the workout, ready to row

The public route has run on real monitors (firmware 39); the library's own Bluetooth link
has only met the simulator. See "What is proven" in the guide.
"""

from _common import link
from pm5_csafe import Goal, Monitor
from pm5_csafe.workouts import public

distance = public(Goal.DISTANCE, 2000, split=500)
time = public(Goal.TIME, 20 * 60)  # the default split: 5 minutes
# A calorie goal is accepted but not honoured by the public route on firmware 39: the
# monitor keeps the previous workout. Read the type back, or use the proprietary route.
calories = public(Goal.CALORIES, 100)

with link(__doc__) as erg:
    print("ready to row, state", Monitor(erg).start_public(distance).state.name)
