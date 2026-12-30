"""Two handlers block the loop, one longer than the other. Which ones?"""

from __future__ import annotations

import asyncio
import time

from velopt.measurement.stall_sampler import StallSampler, baseline


def read_slow_file() -> None:
    time.sleep(0.4)


def hash_password() -> None:
    end = time.perf_counter() + 0.15
    while time.perf_counter() < end:
        sum(range(1000))


async def serve() -> None:
    async with (
        baseline.LateCallback() as late,
        StallSampler(threshold=0.03, interval=0.01) as sampler,
    ):
        for step in (read_slow_file, hash_password):
            await asyncio.sleep(0.03)
            step()
        await asyncio.sleep(0.03)
    print(f"a late callback says: the loop stood still for {late.stalled:.2f} s")
    print("the sampler says where:")
    longest: dict[str, float] = {}
    for site in sampler.report():
        name = site.where.partition(" ")[0]
        longest[name] = longest.get(name, 0.0) + site.seconds
    for name, seconds in sorted(longest.items(), key=lambda item: -item[1])[:2]:
        print(f"  {seconds:.2f} s in {name}")


def main() -> None:
    asyncio.run(serve())


if __name__ == "__main__":
    main()
