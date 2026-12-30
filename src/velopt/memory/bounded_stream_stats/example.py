"""Summarise response times from two workers, and combine what they found."""

from __future__ import annotations

import math
import random

from velopt.memory.bounded_stream_stats import RunningStats
from velopt.memory.bounded_stream_stats.baseline import summarise


def main() -> None:
    pick = random.Random(1)
    times = [round(pick.lognormvariate(3, 0.6), 1) for _ in range(20_000)]
    first, second = RunningStats(times[:12_000], top=3), RunningStats(times[12_000:], top=3)
    both, listed = first.merge(second), summarise(times, top=3)
    for name, one in (("worker 1", first), ("worker 2", second), ("together", both)):
        print(f"{name}: {one.count:>6,} values, mean {one.mean:.3f}, deviation {one.deviation:.3f}")
    spread = math.sqrt(listed.variance or 0)
    print(f"from the list:           mean {listed.mean:.3f}, deviation {spread:.3f}")
    print("smallest, largest:", both.minimum, both.largest(), both.largest() == listed.top)
    print("before any value:", RunningStats().mean)


if __name__ == "__main__":
    main()
