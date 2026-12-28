"""A change makes requests faster. Can the service now serve more of them?"""

from __future__ import annotations

import random

from velopt.measurement.slot_time_capacity import capacity_from_slots
from velopt.measurement.slot_time_capacity.benchmark import Steps, simulate

SLOTS = {"database": 5, "model": 2}


def requests(model: float, remote: float, seed: int = 1) -> list[Steps]:
    pick = random.Random(seed)
    return [
        [
            ("database", 0.020 * pick.uniform(0.5, 1.5)),
            (None, remote * pick.uniform(0.5, 1.5)),
            ("model", model * pick.uniform(0.5, 1.5)),
        ]
        for _ in range(1000)
    ]


def main() -> None:
    versions = {
        "as it is": requests(model=0.050, remote=0.200),
        "remote call twice as fast": requests(model=0.050, remote=0.100),
        "model 20 % faster": requests(model=0.040, remote=0.200),
    }
    for name, work in versions.items():
        _, latencies, records = simulate(work, SLOTS, clients=1)
        found = capacity_from_slots(records, SLOTS)
        saturated, _, _ = simulate(work, SLOTS, clients=200)
        print(f"{name}:")
        print(f"  mean latency at low load {1000 * sum(latencies) / len(latencies):.0f} ms")
        print(f"  ceiling {found.per_second:.0f} a second, set by the {found.limiting}")
        print(f"  under full load it serves {saturated:.0f} a second")


if __name__ == "__main__":
    main()
