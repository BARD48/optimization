"""A server stands still for a minute. Two ways to test it, on simulated time."""

from __future__ import annotations

from velopt.measurement.open_loop.benchmark import Scenario, after_each_answer, on_schedule


def main() -> None:
    scenario = Scenario(requests=300, stall=60.0)
    closed, opened = after_each_answer(scenario), on_schedule(scenario)
    print("a server that answers in 1 s, and stands still once for 60 s")
    print("requests come every 2 s (simulated)")
    for title, outcome in (("next after the answer", closed), ("on schedule", opened)):
        slow = sum(latency > 5 for latency in outcome.stalled)
        print(f"  {title:<22} p99 {outcome.p99:5.1f} s, {slow:>2} requests waited more than 5 s")


if __name__ == "__main__":
    main()
