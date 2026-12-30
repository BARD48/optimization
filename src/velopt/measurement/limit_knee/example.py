"""One program under seven memory limits. None of them kills it after the first."""

from __future__ import annotations

from velopt.measurement.limit_knee import LimitSample, find_knee
from velopt.measurement.limit_knee.baseline import smallest_that_survived

MIB = 1 << 20


def main() -> None:
    # limit in MiB, operations, pages read again, seconds stalled
    runs = [
        (200, 0, 0, 0.0),
        (300, 5_000, 900_000, 41.0),
        (400, 5_000, 520_000, 24.0),
        (500, 5_000, 90_000, 4.1),
        (600, 5_000, 700, 0.1),
        (800, 5_000, 1_100, 0.1),
        (1000, 5_000, 600, 0.1),
    ]
    samples = [
        LimitSample(limit * MIB, operations, refaults, stalled)
        for limit, operations, refaults, stalled in runs
    ]
    knee = find_knee(samples)
    print("limit MiB  read again per operation  stalled per operation")
    for cost in knee.costs:
        print(f"{cost.limit // MIB:9}  {cost.refaults:24.1f}  {cost.stalled * 1000:18.2f} ms")
    survived = smallest_that_survived(samples)
    if knee.limit and knee.too_small and survived:
        print(f"smallest limit that kills nothing: {survived // MIB} MiB")
        print(f"smallest limit that costs nothing: {knee.limit // MIB} MiB")
        print(f"the knee is between {knee.too_small // MIB} and {knee.limit // MIB} MiB")
    print("with the last three runs only:", find_knee(samples[-3:]).reason)


if __name__ == "__main__":
    main()
