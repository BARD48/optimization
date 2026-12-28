"""A request waits for a slot, loads three things side by side, and computes. Where is the time?"""

from __future__ import annotations

import asyncio
import time

from velopt.measurement.stage_times import StageClock


async def load(clock: StageClock, seconds: float) -> None:
    with clock.stage("download", waiting=True):
        await asyncio.sleep(seconds)


def compute(seconds: float) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        sum(range(100))


async def request(clock: StageClock) -> None:
    with clock.stage("wait for a slot", waiting=True):
        await asyncio.sleep(0.05)
    with clock.stage("load"):
        await asyncio.gather(*(load(clock, 0.1) for _ in range(3)))
    with clock.stage("compute"):
        compute(0.03)


def main() -> None:
    clock = StageClock()
    asyncio.run(request(clock))
    report = clock.report()
    print(f"the request took {report.elapsed:.2f} s")
    print(
        f"  working {report.working:.2f} s, waiting {report.waiting:.2f} s, "
        f"untracked {report.untracked:.2f} s"
    )
    print(f"  {'stage':<16} {'count':>5} {'total':>7} {'elapsed':>8} {'exclusive':>10}")
    for name, stage in report.stages.items():
        print(
            f"  {name:<16} {stage.count:>5} {stage.total:>7.2f} {stage.elapsed:>8.2f} "
            f"{stage.exclusive:>10.2f}"
        )


if __name__ == "__main__":
    main()
