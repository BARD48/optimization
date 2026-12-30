"""Three instances, a limit of eight, and a store that goes away while leases are held."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.reliability.local_share import SharedLease, SharedLimiter, SqliteLeases
from velopt.reliability.local_share.benchmark import Breakable


def main() -> None:
    now = 0.0
    with tempfile.TemporaryDirectory() as folder:
        leases = SqliteLeases(Path(folder) / "leases.db")
        store = Breakable(leases)
        limiters = [
            SharedLimiter(
                store, "work", limit=8, instance=n, instances=3, retry_after=5, clock=lambda: now
            )
            for n in range(3)
        ]
        held: list[list[SharedLease]] = [[], [], []]

        def grab(title: str) -> None:
            for number in (0, 1, 2) * 8:
                lease = limiters[number].acquire()
                if lease:
                    held[number].append(lease)
            counts = [len(leases) for leases in held]
            print(f"{title:<34} in use {counts}, together {sum(counts)}")

        def finish() -> None:
            for number, leases in enumerate(held):
                while leases:
                    limiters[number].release(leases.pop())

        print(f"limit 8, shares without the store: {[limiter.share for limiter in limiters]}")
        grab("store reachable:")
        finish()
        store.down = True
        grab("store gone:")
        store.down, now = False, 10.0
        grab("store back, all still working:")
        finish()
        grab("after they have finished:")
        finish()
        leases.close()


if __name__ == "__main__":
    main()
