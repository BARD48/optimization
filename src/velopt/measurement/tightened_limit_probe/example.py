"""Is 60 s a safe limit for a worker without a sign of life? Three workers, in made-up time."""

from __future__ import annotations

import random

from velopt.measurement.tightened_limit_probe import margin_probe
from velopt.measurement.tightened_limit_probe.baseline import longest_seen
from velopt.measurement.tightened_limit_probe.benchmark import Worker


def main() -> None:
    pick = random.Random(4)
    steady = [pick.uniform(0.1, 2) for _ in range(500)]
    workers = {
        "steady worker": Worker(steady),
        "one long silence": Worker([*steady[:250], 35.0, *steady[250:]]),
        "limit not in force": Worker(steady, connected=False),
    }
    for name, worker in workers.items():
        looks = Worker(worker.gaps)
        longest = longest_seen(looks.age, samples=10, every=50, sleep=looks.sleep)
        verdict = margin_probe(worker.run, worker.violate, planned=60, clock=worker.clock)
        print(f"{name}:")
        print(f"  ten looks saw silences of at most {longest:.1f} s")
        print(f"  room to spare: {verdict.proven}; {verdict.reason}")


if __name__ == "__main__":
    main()
