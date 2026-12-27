"""Shared by the examples: choose the link, print the bytes.

python examples/reset.py                          the simulator, no hardware
python examples/reset.py --usb                    the PM on the USB cable
python examples/reset.py --bluetooth 430000000    the number on its Connect screen
"""

import argparse

from pm5_csafe.fake import FakeLink, FakePm5
from pm5_csafe.link import LinkBase, print_trace


def link(description: str | None, simulated: FakePm5 | None = None) -> LinkBase:
    parser = argparse.ArgumentParser(description=(description or "").splitlines()[0])
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--usb", action="store_true", help="the PM on the USB cable")
    choice.add_argument("--bluetooth", metavar="NUMBER", help="the number on the Connect screen")
    arguments = parser.parse_args()
    if arguments.usb:
        from pm5_csafe.usb import UsbLink

        return UsbLink(trace=print_trace)
    if arguments.bluetooth:
        from pm5_csafe.bluetooth import BluetoothLink

        return BluetoothLink(arguments.bluetooth, trace=print_trace)
    print("simulated monitor")
    return FakeLink(simulated, trace=print_trace)
