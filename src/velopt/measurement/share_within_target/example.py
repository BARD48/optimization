"""A service "gets faster" because its slow requests now fail."""

from __future__ import annotations

from velopt.measurement.share_within_target import share_within
from velopt.measurement.share_within_target.baseline import percentile_of_successes
from velopt.measurement.share_within_target.benchmark import make_load


def main() -> None:
    load = make_load(400)
    print("400 requests; the target, fixed beforehand, is 1 s")
    for name, seconds in (("no time limit", load.patient), ("limit of 1.2 s", load.limited)):
        p95 = percentile_of_successes(seconds, 0.95)
        result = share_within(seconds, 1.0)
        assert result is not None and p95 is not None
        print(f"\n{name}: {result.failed} requests failed")
        print(f"  95th percentile of the successful ones: {p95:.2f} s")
        print(
            f"  finished within 1 s: {result.share:.1%} of all"
            f" (interval {result.low:.1%} to {result.high:.1%})"
        )
    print("\nthe percentile looks better; just as many requests were answered in time as before")


if __name__ == "__main__":
    main()
