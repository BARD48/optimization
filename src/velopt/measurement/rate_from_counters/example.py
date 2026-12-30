"""Replicas with 10 requests a second each: one restarts, one joins, one misses a reading."""

from __future__ import annotations

from velopt.measurement.rate_from_counters import CounterRate
from velopt.measurement.rate_from_counters.baseline import RateOfSum

READINGS: list[tuple[str, dict[str, float]]] = [
    ("start", {"a": 50_000, "b": 80_000}),
    ("nothing special", {"a": 50_100, "b": 80_100}),
    ("a restarts", {"a": 60, "b": 80_200}),
    ("c joins", {"a": 160, "b": 80_300, "c": 5_000}),
    ("b does not answer", {"a": 260, "c": 5_100}),
    ("b is back", {"a": 360, "b": 80_500, "c": 5_200}),
]


def main() -> None:
    of_sum, by_replica = RateOfSum(), CounterRate()
    print(f"{'':<18} {'of the sum':>12} {'by replica':>12}  from")
    for number, (event, readings) in enumerate(READINGS):
        usual = of_sum.update(readings, at=number * 10.0)
        result = by_replica.update(readings, at=number * 10.0)
        columns = [
            "unknown" if rate is None else f"{rate:.0f}/s" for rate in (usual, result.per_second)
        ]
        print(f"{event:<18} {columns[0]:>12} {columns[1]:>12}  {result.replicas} replicas")


if __name__ == "__main__":
    main()
