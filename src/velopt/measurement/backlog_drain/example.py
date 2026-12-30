"""Eight workers that start cold, jobs of ten milliseconds on average, on simulated time."""

from __future__ import annotations

import asyncio
import random

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.backlog_drain import baseline, drain_backlog, drain_rate


def main() -> None:
    draw = random.Random(1)
    jobs = [draw.choice([0.004, 0.008, 0.018]) for _ in range(800)]

    cold = 8  # the first job of each worker also opens a connection

    async def handle(seconds: float) -> None:
        nonlocal cold
        warmup, cold = (0.4, cold - 1) if cold else (0.0, 0)
        await asyncio.sleep(seconds + warmup)

    async def run() -> None:
        await asyncio.sleep(0)
        drain = await drain_backlog(jobs, handle, workers=8, timeout=3600)
        found = drain_rate(drain.completions, workers=8, dry_at=drain.dry_at)
        total = baseline.total_rate([c.at for c in drain.completions], drain.started)
        truth = 8 / (sum(jobs) / len(jobs))
        print(f"true capacity {truth:.0f}/s, jobs over total time {total:.0f}/s")
        assert found.interval is not None
        low, high = found.interval
        print(f"from the window {found.rate:.0f}/s, between {low:.0f} and {high:.0f}")
        print(f"second half over first: {found.drift:.2f}, steady: {found.steady}")

    run_virtual(run())


if __name__ == "__main__":
    main()
