"""Ask for something impossible, see the refusal, find the reason.

> F1 21 03 D0 07 24 1A 07 05 05 80 B8 0B 00 00 24 02 00 00 D9 F2
     2000 m with 3000 m splits (0BB8)
< F1 91 91 F2
     91 = bit 7, 10 = REJECTED, state 1 = READY. Nothing says why
> F1 1A 01 C9 D2 F2
     1A 01 C9         public wrapper, GET_ERROR_VALUE
< F1 01 1A 04 C9 02 41 00 95 F2
     C9 02 41 00      0041 = 65: the split does not suit the workout
"""

from _common import link
from pm5_csafe import Cmd, Monitor, Pm, Units, Wrapper, long, wrap
from pm5_csafe.error_codes import ERRORS

# workouts.public() would refuse this split: the frame is laid out by hand.
split = long(Pm.SET_SPLIT_DURATION, b"\x80" + (3000).to_bytes(4, "little"))
contents = (
    long(Cmd.SET_DISTANCE_GOAL, (2000).to_bytes(2, "little") + bytes((Units.METRES,)))
    + wrap(Wrapper.PUBLIC, split)
    + long(Cmd.SET_PROGRAM, bytes(2))
)

with link(__doc__) as erg:
    reply = erg.exchange(contents)
    if reply.status.accepted:
        print("accepted")
    else:
        error = Monitor(erg).last_error()
        print(reply.status.previous.name, error, ERRORS.get(error or 0, "no reason given"))
