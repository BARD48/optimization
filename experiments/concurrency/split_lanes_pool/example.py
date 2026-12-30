"""Four reports arrive while the lane for mails is empty."""

from __future__ import annotations

import asyncio
import time

from experiments.concurrency.split_lanes_pool import SplitLanes, baseline


async def demonstrate() -> None:
    for name, pool in (
        ("four shared places", baseline.SharedPool(4)),
        ("two and two", SplitLanes({"reports": 2, "mails": 2})),
    ):
        started = time.perf_counter()

        async def report(pool: baseline.SharedPool | SplitLanes = pool) -> None:
            async with pool.place("reports"):
                await asyncio.sleep(0.05)

        await asyncio.gather(*(report() for _ in range(4)))
        taken = (time.perf_counter() - started) * 1000
        print(f"{name:19} four reports done after {taken:4.0f} ms")
    print("the two places for mails were free all the time")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
