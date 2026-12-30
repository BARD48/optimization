"""A large job and then a small one, measured here and in new processes; and a failing one."""

from __future__ import annotations

import operator

from velopt.measurement.fresh_process_run import FreshRun, FreshRunFailed, baseline, run_fresh
from velopt.measurement.fresh_process_run.benchmark import MIB, hold


def _growth(run: FreshRun[int]) -> str:
    if run.peak_rss is None or run.peak_before is None:
        return "unknown"
    return f"{(run.peak_rss - run.peak_before) / MIB:.0f} MiB"


def main() -> None:
    print("how far each job raised the peak of its process")
    for size in (96, 16):
        here, fresh = baseline.run_here(hold, (size,)), run_fresh(hold, (size,))
        print(
            f"  a job of {size:>2} MiB: in this process {_growth(here):>7}, "
            f"in a new one {_growth(fresh):>7}"
        )
    try:
        run_fresh(operator.truediv, (1, 0))
    except FreshRunFailed as failure:
        print(f"a failure is reported: {failure}")
    try:
        run_fresh(lambda: 1)
    except ValueError as error:
        print(f"a function without a name is refused: {str(error).partition(';')[2].strip()}")


if __name__ == "__main__":
    main()
