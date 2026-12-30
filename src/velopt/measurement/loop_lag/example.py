"""One handler blocks the loop for a moment: the mean stays calm, the probe does not."""

from __future__ import annotations

import asyncio
import time
from functools import partial

from velopt.measurement.loop_lag import LoopLagProbe, baseline


async def handle(number: int) -> int:
    if number == 150:
        time.sleep(0.12)  # noqa: ASYNC251  the mistake that is to be found
    await asyncio.sleep(0)
    return number


async def serve() -> None:
    times = baseline.RequestTimes()
    async with LoopLagProbe(interval=0.01) as probe:
        for number in range(300):
            await times.timed(partial(handle, number))
            if number % 20 == 0:
                await asyncio.sleep(0.001)
    seen = probe.summary()
    print(f"300 requests, mean {times.mean * 1000:.2f} ms: looks healthy")
    print(f"{seen.beats} beats of the probe, worst {seen.worst * 1000:.0f} ms late")
    for bound, count in seen.buckets:
        if count:
            print(f"  up to {bound * 1000:>6.1f} ms late: {count}")


def main() -> None:
    asyncio.run(serve())


if __name__ == "__main__":
    main()
