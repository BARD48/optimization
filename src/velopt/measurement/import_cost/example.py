"""Two modules, imported here and in a fresh interpreter. One of them does not exist."""

from __future__ import annotations

import importlib

from velopt.measurement.import_cost import baseline, import_cost


def main() -> None:
    names = ["asyncio", "no_such_module"]
    importlib.import_module(names[0])  # as in any program that has been running for a while
    for name in names:
        here, fresh = baseline.import_cost(name), import_cost(name, runs=1)
        if fresh.seconds is None:
            print(f"{name}: {fresh.error}")
            continue
        peak = "n/a" if fresh.peak_bytes is None else f"{fresh.peak_bytes / 2**20:.1f} MiB"
        print(f"{name}: here {(here.seconds or 0) * 1000:.3f} ms and {here.modules} modules")
        print(f"  at start-up {fresh.seconds * 1000:.1f} ms, {fresh.modules} modules, {peak}")


if __name__ == "__main__":
    main()
