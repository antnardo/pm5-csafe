"""Try the main functions on a monitor, one after the other, and say what worked.

> F1 80 80 F2    the first question, GET_STATUS

    python examples/check_monitor.py --route public --bluetooth 430000000
    python examples/check_monitor.py --route proprietary --bluetooth 430000000

One route at a time: Concept2 asks programs not to mix them. Turn the monitor off and on
between the two, or a failure of the second may come from the first.

Nobody should be rowing: the workout on the monitor is replaced. If a step fails, the
bytes printed above it are what a report needs.
"""

import time
from collections.abc import Callable

from _common import open_link, options
from pm5_csafe import DisplayUnits, Goal, Interval, Monitor, Refused
from pm5_csafe.workouts import fixed, intervals, public

Step = tuple[str, Callable[[], object]]


def public_route(monitor: Monitor) -> list[Step]:
    def goal() -> str:
        time.sleep(2)
        metres = monitor.fine().metres
        return f"{metres} m to row" + ("" if metres == 2000 else ", NOT the 2000 expected")

    return [
        ("status", monitor.status),
        ("identity", monitor.identity),
        ("measurements", monitor.measurements),
        ("reset", monitor.reset),
        ("2000 m", lambda: monitor.start_public(public(Goal.DISTANCE, 2000, split=500))),
        ("goal read back", goal),
        ("reset during a workout", monitor.reset),
    ]


def proprietary_route(monitor: Monitor) -> list[Step]:
    def look(action: Callable[[], object], expected: str) -> Callable[[], str]:
        def step() -> str:
            action()
            time.sleep(2)
            return f"does the screen show {expected}?"

        return step

    def units(value: DisplayUnits, expected: str) -> Step:
        return f"units: {expected}", look(lambda: monitor.show(value), expected)

    every_500 = Interval(Goal.DISTANCE, 500, rest=30)
    return [
        ("status", monitor.status),
        ("2000 m", look(lambda: monitor.start(fixed(Goal.DISTANCE, 2000, split=500)), "2000 m")),
        units(DisplayUnits.WATTS, "watts"),
        units(DisplayUnits.CALORIES_PER_HOUR, "calories per hour"),
        units(DisplayUnits.PACE, "the pace"),
        ("terminate", monitor.terminate),
        ("intervals", look(lambda: monitor.start(intervals(every_500)), "500 m, 30 s of rest")),
        ("terminate the intervals", monitor.terminate),
    ]


ROUTES = {"public": public_route, "proprietary": proprietary_route}

parser = options(__doc__)
parser.add_argument("--route", choices=ROUTES, default="public", help="one per session")
arguments = parser.parse_args()

results = []
with open_link(arguments) as erg:
    for name, step in ROUTES[arguments.route](Monitor(erg)):
        print(f"\n== {name}")
        try:
            results.append((name, f"ok       {step() or ''}"))
        except Refused as refusal:
            results.append((name, f"REFUSED  {refusal}"))
        except TimeoutError:
            results.append((name, "SILENCE"))

print(f"\n== summary, {arguments.route} route")
for name, result in results:
    print(f"{name:<26} {result}")
