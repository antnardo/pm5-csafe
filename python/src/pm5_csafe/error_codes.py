"""The error numbers most often met, in our own words.

The official document lists several hundred of them, from page 122 on.
``python -m pm5_csafe --error 65-1000`` explains one, ``--error`` alone lists these.
"""

ERRORS = {
    4: "a button is stuck, or was held down at start-up",
    50: "wrong drag factor",
    51: "wrong drag factor",
    52: "wrong drag factor",
    53: "wrong drag factor",
    54: "wrong drag factor",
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
    380: "invalid command",
    381: "wrong workout number",
    383: "wrong kind of frame",
    384: "wrong frame size",
    1700: "race: wrong workout type",
    1701: "race: wrong settings",
    1702: "race: a flywheel is still turning",
}


def explain_error(shown: str) -> str:
    """Explain a number as the screen shows it: ``65-1000`` is error 65 on screen 1000."""
    number, dash, screen = shown.strip().partition("-")
    # isdecimal alone would let other alphabets through
    if not all(part.isascii() and part.isdecimal() for part in (number, *([screen] if dash else []))):
        raise ValueError(f"{shown!r} is not an error number, such as 65 or 65-1000")
    meaning = ERRORS.get(int(number), "not in this table, see appendix D of the official document")
    where = f" (on screen {screen})" if dash else ""
    return f"{int(number)}: {meaning}{where}"
