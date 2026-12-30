"""Two candidates, one owner: only its loop does rounds."""

from __future__ import annotations

import asyncio
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path

from velopt.concurrency.loops_apart import LoopHost, SqliteLease


async def _run(path: Path) -> None:
    done: dict[str, int] = {"first": 0, "second": 0}
    stop = asyncio.Event()

    def step(who: str) -> Callable[[], Awaitable[None]]:
        async def round_() -> None:
            done[who] += 1
            if sum(done.values()) >= 5:
                stop.set()

        return round_

    leases, hosts = [], []
    for who in done:
        leases.append(SqliteLease(path, "loops", ttl=30, owner=who))
        hosts.append(LoopHost(leases[-1]))
        hosts[-1].add("cleanup", 0.01, step(who))
    await asyncio.gather(*(host.run(stop) for host in hosts))
    for lease in leases:
        lease.close()
    print(f"rounds done by each candidate: {done}")


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(_run(Path(folder) / "lease.db"))


if __name__ == "__main__":
    main()
