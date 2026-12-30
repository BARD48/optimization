"""A small store passes the known cases. Random steps find what is wrong with it."""

from __future__ import annotations

from functools import partial

from velopt.measurement.invariant_chaos.baseline import run_known_cases
from velopt.measurement.invariant_chaos.benchmark import (
    FAULTS,
    INVARIANTS,
    KNOWN_CASES,
    MISTAKES,
    OPERATIONS,
    SmallStore,
    search,
)


def main() -> None:
    for mistake in (None, *MISTAKES):
        print(f"a store that {mistake or 'is correct'}")
        known = run_known_cases(
            partial(SmallStore, mistake),
            {**OPERATIONS, **FAULTS},
            INVARIANTS,
            KNOWN_CASES,
        )
        print(f"  {len(KNOWN_CASES)} known cases: {'; '.join(known) or 'pass'}")
        report = search(mistake)
        failure = report.failure
        if failure is None:
            print(f"  {report.runs} random runs, {report.steps} steps: pass")
        else:
            print(f"  random run {report.runs}: {failure.broken}, {failure.error}")
            print(f"    after {', '.join(step.name for step in failure.steps)}", end="")
            print(f" (shortened from {failure.found_with} steps, seed {failure.seed})")


if __name__ == "__main__":
    main()
