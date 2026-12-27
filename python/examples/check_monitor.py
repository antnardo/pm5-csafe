"""Try the main functions on a monitor, one after the other, and say what worked.

> F1 80 80 F2    the first question, GET_STATUS

    python examples/check_monitor.py --bluetooth 430000000

Nobody should be rowing: the monitor is reset, then shows a 2000 m workout. If a step
fails, the bytes printed above it are what a report needs.
"""

import time
from collections.abc import Callable

from _common import link
from pm5_csafe import DisplayUnits, Goal, Interval, Monitor, Refused
from pm5_csafe.workouts import intervals, public

with link(__doc__) as erg:
    monitor = Monitor(erg)

    def show_units() -> str:
        for units in (DisplayUnits.WATTS, DisplayUnits.CALORIES_PER_HOUR, DisplayUnits.PACE):
            monitor.show(units)
            time.sleep(2)
        return "look at the screen: watts, calories per hour, pace"

    def program_intervals() -> str:
        monitor.reset()
        monitor.start(intervals(Interval(Goal.DISTANCE, 500, rest=30)))
        return "look at the screen: 500 m, 30 s of rest"

    steps: list[tuple[str, Callable[[], object]]] = [
        ("status", monitor.status),
        ("identity", monitor.identity),
        ("measurements", monitor.measurements),
        ("reset", monitor.reset),
        ("2000 m, public route", lambda: monitor.start_public(public(Goal.DISTANCE, 2000, split=500))),
        ("fine distance, 2000 expected", lambda: (time.sleep(2), monitor.fine())[1]),
        ("display units, proprietary", show_units),
        ("terminate, proprietary", monitor.terminate),
        ("intervals, proprietary", program_intervals),
        ("end", monitor.terminate),
    ]
    results = []
    for name, step in steps:
        print(f"\n== {name}")
        try:
            results.append((name, f"ok       {step() or ''}"))
        except Refused as refusal:
            results.append((name, f"REFUSED  {refusal}"))
        except TimeoutError:
            results.append((name, "SILENCE"))
    print("\n== summary")
    for name, result in results:
        print(f"{name:<30} {result}")
