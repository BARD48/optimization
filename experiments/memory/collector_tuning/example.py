"""Count how often the collector runs while the same table is built."""

from __future__ import annotations

import gc

from experiments.memory.collector_tuning import tuned_collector
from experiments.memory.collector_tuning.baseline import default_collector


def build() -> list[dict[str, list[int]]]:
    return [{"numbers": [n, n + 1]} for n in range(50_000)]


def collections() -> int:
    return sum(generation["collections"] for generation in gc.get_stats())


def main() -> None:
    before, tables = gc.get_threshold(), []
    for name, settings in (("default", default_collector()), ("tuned", tuned_collector())):
        start = collections()
        with settings:
            tables.append(build())
        print(f"{name:8} collections while building: {collections() - start}")
    print("same table:", tables[0] == tables[1])
    print("settings restored:", gc.get_threshold() == before)


if __name__ == "__main__":
    main()
