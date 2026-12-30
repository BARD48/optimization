"""Four functions that all pass the usual two tests. Three of them break on a later step."""

from __future__ import annotations

from functools import partial

from velopt.measurement.allocation_failure_sweep import baseline, sweep_failures
from velopt.measurement.allocation_failure_sweep.benchmark import BUILDERS, HANDLES


def main() -> None:
    for name, build in BUILDERS.items():
        print(f"{name}: {(build.__doc__ or '').strip()}")
        usual = baseline.two_tests(partial(build, 3))
        print(f"  two tests: {'; '.join(usual) or 'pass'}")
        report = sweep_failures(partial(build, 3), gauge=lambda: HANDLES.open)
        for problem in report.problems:
            print(f"  sweep: {problem}")
        if not report.problems:
            print(f"  sweep: all {len(report.outcomes)} steps may fail")
        HANDLES.open = 0


if __name__ == "__main__":
    main()
