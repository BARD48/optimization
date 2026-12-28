"""What does a debug line that nobody reads add to a small function?"""

from __future__ import annotations

import logging

from velopt.measurement.observer_cost import baseline, measure_observer

log = logging.getLogger("velopt.example")
log.addHandler(logging.NullHandler())
log.setLevel(logging.INFO)
VALUES = list(range(300))


def work() -> int:
    return sum(VALUES)


def work_with_a_formatted_line() -> int:
    total = sum(VALUES)
    log.debug(f"the sum of {VALUES[:20]} and more is {total}")  # formatted, then dropped
    return total


def main() -> None:
    seen = baseline.measure(work_with_a_formatted_line, loops=1000)
    found = measure_observer(work, work_with_a_formatted_line)
    print(f"the instrumented function takes {seen * 1e6:.2f} us a call")
    print(f"  the work itself:        {found.plain * 1e6:.2f} us")
    print(f"  the dropped debug line: {found.cost * 1e6:.2f} us")
    print(f"  the timing loop:        {found.probe * 1e6:.2f} us, taken off")
    print("  slower in every pair:  ", "yes" if found.clear else "no")


if __name__ == "__main__":
    main()
