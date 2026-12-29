"""A pool that loses a connection only if the cancellation arrives while it is being prepared."""

from __future__ import annotations

import asyncio
from functools import partial

from velopt.measurement.cancellation_sweep import Trial, baseline, sweep_cancellations
from velopt.measurement.cancellation_sweep.benchmark import Pool, lease


def _trial(careful: bool) -> Trial:
    return lease(Pool(careful=careful), 3)


async def main_async() -> None:
    for name, careful in (("faulty pool", False), ("careful pool", True)):
        once = await baseline.cancel_once_after(lease(Pool(careful=careful), 3), turns=3)
        report = await sweep_cancellations(partial(_trial, careful))
        print(f"{name}: one test finds {once or 'nothing'}")
        print(f"  the sweep cancelled at {len(report.places)} places, {len(report.runs)} runs")
        for line in report.problems:
            print(f"  {line}")


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
