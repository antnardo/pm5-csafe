"""Receive the measurements over Bluetooth, without asking for them.

Characteristic 0x0031, 19 bytes, low byte first:
D4 30 00   0030D4 = 12500, in 0.01 s: 125 s
88 13 00   001388 = 5000, in 0.1 m: 500 m
03 01 01   workout type, interval type, workout state
01 02      rowing, stroke state (2: driving)
D0 07 00   total work distance
D0 07 00   workout duration, 80 its unit (metres)
78         drag factor, 120

    python examples/live_measurements.py 430000000
"""

import argparse
import time

from pm5_csafe.bluetooth import ADDITIONAL_STROKE, GENERAL_STATUS, BluetoothLink
from pm5_csafe.readings import additional_stroke, general_status

parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
parser.add_argument("number", help="the number on the Connect screen")

with BluetoothLink(parser.parse_args().number) as pm5:
    pm5.set_sample_rate(1)  # every 500 ms
    pm5.subscribe(GENERAL_STATUS, lambda data: print(general_status(data)))
    pm5.subscribe(ADDITIONAL_STROKE, lambda data: print(additional_stroke(data)))
    time.sleep(60)
