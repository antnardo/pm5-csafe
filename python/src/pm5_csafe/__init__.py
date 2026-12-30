"""Talk to a Concept2 PM5 over USB or Bluetooth, with the CSAFE protocol.

The core has no dependency. ``pm5_csafe.usb`` needs hidapi and ``pm5_csafe.bluetooth``
needs bleak, both imported only when a link is opened.

Unofficial project, not affiliated with Concept2.
"""

from pm5_csafe.commands import Cmd, Pm, Units, Wrapper, long, pack, wrap
from pm5_csafe.frame import Frame, FrameAssembler, FrameError, chunks, decode, encode
from pm5_csafe.monitor import Monitor, NotTaken, Refused
from pm5_csafe.reply import Item, Previous, Reply, State, Status, answers, parse
from pm5_csafe.workouts import DisplayUnits, Goal, Interval

__version__ = "0.1.0"

__all__ = [
    "Cmd",
    "DisplayUnits",
    "Frame",
    "FrameAssembler",
    "FrameError",
    "Goal",
    "Interval",
    "Item",
    "Monitor",
    "NotTaken",
    "Pm",
    "Previous",
    "Refused",
    "Reply",
    "State",
    "Status",
    "Units",
    "Wrapper",
    "answers",
    "chunks",
    "decode",
    "encode",
    "long",
    "pack",
    "parse",
    "wrap",
]
