"""Cut a frame of 29 bytes in two writes, and join the reply.

> F1 76 18 01 01 03 03 05 80 00 00 07 D0 05 05 80 00 00 01 90    20 bytes
> 14 01 01 13 02 01 01 28 F2                                      9 bytes

20 bytes is the limit of one Bluetooth write, 120 that of a frame. No hardware here: the
links do all this by themselves.
"""

from pm5_csafe import Goal, Interval, chunks, encode
from pm5_csafe.frame import FrameAssembler
from pm5_csafe.workouts import fixed, variable_intervals

(contents,) = fixed(Goal.DISTANCE, 2000, split=400)
frame = encode(contents)
pieces = chunks(frame)
for piece in pieces:
    print(len(piece), piece.hex(" ").upper())

assembler = FrameAssembler()
for piece in pieces:
    for whole in assembler.feed(piece):
        print("joined:", whole == frame)

# Beyond 120 bytes, the commands themselves must be shared between frames, never cut.
workout = variable_intervals([Interval(Goal.DISTANCE, 500, rest=60)] * 10)
print([len(encode(part)) for part in workout], "bytes for ten intervals")
