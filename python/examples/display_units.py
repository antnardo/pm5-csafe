"""Change the units on the screen, without touching the workout.

> F1 76 04 13 02 01 20 42 F2
     76 04      proprietary wrapper, 4 bytes inside
     13 02      SET_SCREEN_STATE, 2 bytes
     01 20      workout screen, value 32: watts
     42         checksum
< F1 81 76 01 13 E5 F2
     13         done. The screen itself follows a moment later

13 is a command only INSIDE the wrapper. Alone in a frame, it means SET_TIMEOUT.
"""

from _common import link
from pm5_csafe import DisplayUnits, Monitor

with link(__doc__) as erg:
    Monitor(erg).show(DisplayUnits.WATTS)
