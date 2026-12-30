"""From which share of repeats on does this cache pay? Costs are counted, not timed."""

from __future__ import annotations

from collections.abc import Sequence

from velopt.measurement.repeat_share_sweep import sweep
from velopt.measurement.repeat_share_sweep.baseline import one_workload

ANSWER, LOOKUP, STORE = 10, 2, 1


def without(trace: Sequence[int]) -> float:
    return ANSWER * len(trace)


def with_cache(trace: Sequence[int]) -> float:
    stored: set[int] = set()
    cost = 0
    for key in trace:
        cost += LOOKUP
        if key not in stored:
            cost += ANSWER + STORE
            stored.add(key)
    return cost


def main() -> None:
    ratio = one_workload(without, with_cache)
    print(f"one workload, half of it repeated: the cache costs {ratio:.2f} times as much")
    result = sweep(without, with_cache)
    print("repeats   cost with the cache / without")
    for point in result.points:
        print(f"{point.share:7.0%}   {point.ratio:.2f} {'#' * round(point.ratio * 30)}")
    print(f"the cache pays from {result.crossing or 0:.0%} repeats on; what does your log say?")


if __name__ == "__main__":
    main()
