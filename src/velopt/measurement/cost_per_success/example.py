"""Two versions of a service. One looks cheaper because it fails more often."""

from __future__ import annotations

from velopt.measurement.cost_per_success import (
    CounterReading,
    baseline,
    cost_per_success,
    idle_rate,
)


def main() -> None:
    quiet = [CounterReading(at=0, used=100.0, successes=0), CounterReading(60, 103.0, 0)]
    resting = idle_rate(quiet)
    print(f"idle, the service uses {resting:.2f} CPU seconds a second")
    # Counters at the start and at the end of ten minutes of load: CPU seconds, answers, failures.
    for name, start, end, answered, failed in (
        ("old version", 103.0, 333.0, 10_000, 0),
        ("new version", 103.0, 283.0, 4_000, 8_000),
    ):
        naive = baseline.cost_per_request(end, answered + failed)
        found = cost_per_success(
            [CounterReading(0, start, 0), CounterReading(600, end, answered)],
            idle_per_second=resting,
        )
        print(
            f"{name}: {naive * 1000:5.1f} ms a request, "
            f"{(found.cost or 0) * 1000:5.1f} ms for each answer that was given"
        )
    nothing = cost_per_success([CounterReading(0, 0, 0), CounterReading(600, 50, 0)])
    print("all requests failed:", nothing.cost, "-", nothing.reason)


if __name__ == "__main__":
    main()
