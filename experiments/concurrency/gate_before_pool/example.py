"""Nine tasks, three connections, and where the waiting happens."""

from __future__ import annotations

import asyncio

from experiments.concurrency.gate_before_pool import GatedPool, baseline


async def demonstrate() -> None:
    for name in ("pool only", "gate and pool"):
        connections: asyncio.Queue[str] = asyncio.Queue()
        for number in range(3):
            connections.put_nowait(f"connection {number}")
        pool = (
            GatedPool(connections.get, connections.put_nowait, places=3)
            if name == "gate and pool"
            else baseline.PlainPool(connections.get, connections.put_nowait)
        )

        async def query(pool: GatedPool[str] | baseline.PlainPool[str] = pool) -> None:
            async with pool.lease():
                await asyncio.sleep(0.03)

        await asyncio.gather(*(query() for _ in range(9)))
        waits = pool.waits
        print(
            f"{name:14} waited at the gate {waits.gate:.2f} s, in the pool {waits.pool:.2f} s, "
            f"together {waits.total:.2f} s"
        )


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
