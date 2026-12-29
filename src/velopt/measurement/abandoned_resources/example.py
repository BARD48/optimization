"""Two ways to lose a connection among many requests: the watch names both."""

from __future__ import annotations

import asyncio

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.abandoned_resources import LeaseWatch
from velopt.measurement.abandoned_resources.benchmark import Pool, traffic


async def main_async() -> None:
    pool = Pool()
    with LeaseWatch(grace=0, clock=asyncio.get_running_loop().time, depth=1) as watch:
        watch.instrument(pool)
        watch.note_cancels()
        lost, working = await traffic(pool, 200, watch.check)
        print(f"{lost} connections lost, {working} held by jobs that still run")
        for cause in watch.causes():
            print(f"  {cause.count:3} x {cause.state}: {', '.join(cause.lease)}")
            print(f"        taken in {cause.taken_at[0]}")


def main() -> None:
    run_virtual(main_async())  # minutes pass in no time


if __name__ == "__main__":
    main()
