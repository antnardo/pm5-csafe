"""The error numbers most often met, in our own words.

The official document lists several hundred of them, from page 122 on.
"""

ERRORS = {
    64: "the workout duration is out of limits",
    65: "the split does not suit the workout",
    66: "the rest duration is out of limits",
    67: "wrong number of intervals",
    68: "unknown workout type",
    121: "invalid command",
    123: "frame for another address",
    128: "command that needs an authorisation",
    129: "command refused",
    160: "wrong byte stuffing",
    161: "wrong checksum",
    164: "short command not understood",
    165: "long command not understood",
    166: "frame too long",
    383: "wrong kind of frame",
    384: "wrong frame size",
}
