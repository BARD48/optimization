"""A service that was fine for a long time breaks, and comes back."""

from __future__ import annotations

from velopt.reliability.outcome_window import OutcomeWindow
from velopt.reliability.outcome_window.baseline import TotalCounters


def main() -> None:
    totals, window = TotalCounters(), OutcomeWindow(20, minimum=5, fail_at=0.5, recover_at=0.1)
    phases = [("good", True, 1000), ("outage", False, 60), ("good again", True, 60)]
    number = 0
    for name, ok, count in phases:
        print(f"-- {count} outcomes: {name}")
        for _ in range(count):
            number += 1
            for label, watcher in (("totals", totals), ("window", window)):
                changed = watcher.record(ok)
                if changed:
                    print(f"   outcome {number}: {label} says {changed.value}")
    print(f"totals ended {totals.health.value} and never noticed the outage")
    print(f"window ended {window.health.value} after {window.state().changes} changes")


if __name__ == "__main__":
    main()
