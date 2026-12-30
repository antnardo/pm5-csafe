"""Talk to a Concept2 PM5 over USB or Bluetooth, with the CSAFE protocol.

The core has no dependency. ``pm5_csafe.usb`` needs hidapi and ``pm5_csafe.bluetooth``
needs bleak, both imported only when a link is opened.

Unofficial project, not affiliated with Concept2.
"""

from pm5_csafe.commands import Cmd, Pm, Units, Wrapper, long, pack, wrap
from pm5_csafe.frame import Frame, FrameAssembler, FrameError, chunks, decode, encode
from pm5_csafe.monitor import Locked, Monitor, NotTaken, Programmed, Refused
from pm5_csafe.programs import Fixed, Intervals, JustRow, Stored, Variable
from pm5_csafe.reply import Item, Previous, Reply, State, Status, answers, parse
from pm5_csafe.workouts import CaloriesPerHour, DisplayUnits, Goal, Interval, Pace, Watts

__version__ = "0.1.0"

__all__ = [
    "CaloriesPerHour",
    "Cmd",
    "DisplayUnits",
    "Fixed",
    "Frame",
    "FrameAssembler",
    "FrameError",
    "Goal",
    "Interval",
    "Intervals",
    "Item",
    "JustRow",
    "Locked",
    "Monitor",
    "NotTaken",
    "Pace",
    "Pm",
    "Previous",
    "Programmed",
    "Refused",
    "Reply",
    "State",
    "Status",
    "Stored",
    "Units",
    "Variable",
    "Watts",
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
