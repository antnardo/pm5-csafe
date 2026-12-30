"""A PM5 in memory, to write and test programs without a rowing machine.

``FakePm5`` answers frame contents. ``FakeLink`` reaches it directly, ``FakeHid``
stands for the ``hid`` module and ``FakeRadio`` for a Bluetooth client: the last two
exercise the real links, with the faults you ask for.

    pm = FakePm5()
    link = FakeLink(pm)
    ...                                 # program 500 m through the link
    pm.start_rowing(speed=4.0)          # 2:05 per 500 m
    pm.wait(60)                         # one minute later, at once

Time stands still until you move it, so a test gives the same result every time.
``FakePm5(clock=time.monotonic)`` lives in real time instead.

Without a setting it behaves as the two monitors we had in hand. Each behaviour names
its proof: [p. N] of the official document, [real], [shared] or [assumed], as in the
guide. Do not take what is assumed for the behaviour of a real monitor.

Not simulated: intervals (the last one programmed counts as a single goal), rest,
targets, heart rate belts, and the Bluetooth rowing notifications. The force curve and the
heartbeats are those you give it.
"""

from pm5_csafe.fake.links import FakeChain, FakeHid, FakeLink, FakeRadio, Fault
from pm5_csafe.fake.monitor import DURATION_ERROR, SPLIT_ERROR, FakePm5, Quirks, Refusal
from pm5_csafe.fake.session import Phase, Rower, Session

__all__ = [
    "DURATION_ERROR",
    "SPLIT_ERROR",
    "FakeChain",
    "FakeHid",
    "FakeLink",
    "FakePm5",
    "FakeRadio",
    "Fault",
    "Phase",
    "Quirks",
    "Refusal",
    "Rower",
    "Session",
]
