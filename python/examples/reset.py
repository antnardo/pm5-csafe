"""Reset the monitor, and check that it did.

> F1 86 86 F2    GO_FINISHED: ends a workout in progress
< F1 B1 B1 F2    B1 = bit 7, 30 = not ready, state 1: there was none. No matter
> F1 81 81 F2    RESET
< F1 01 01 F2    01 = bit 7 has changed, frame accepted, state READY

The first reply must not be taken for the second one: bit 7 tells them apart.
"""

from _common import link
from pm5_csafe import Monitor, Refused

with link(__doc__) as erg:
    try:
        print("done, state", Monitor(erg).reset().state.name)
    except Refused as refusal:
        print("refused:", refusal)
    except TimeoutError:
        print("no reply: not the same thing as a refusal")
