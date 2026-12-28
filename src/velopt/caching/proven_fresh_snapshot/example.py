"""Settings in a store, a channel inside this process, and a clock that the example moves."""

from __future__ import annotations

import asyncio

from velopt.caching.proven_fresh_snapshot import ProvenSnapshot


class Store:
    """One versioned value. Changes and markers reach the listener in the order they were sent."""

    def __init__(self) -> None:
        self.version, self.limit, self.reads = 1, 10, 0
        self.listener: ProvenSnapshot[int] | None = None

    async def read(self) -> tuple[int, int]:
        self.reads += 1
        await asyncio.sleep(0)
        return self.version, self.limit

    def write(self, limit: int) -> None:
        self.version, self.limit = self.version + 1, limit
        if self.listener:
            self.listener.changed(self.version)

    async def send_marker(self, marker: int) -> None:
        if self.listener:
            self.listener.marker_returned(marker)


async def _run() -> None:
    now, store = [0.0], Store()
    async with ProvenSnapshot(store.read, store.send_marker, max_age=5, clock=lambda: now[0]) as s:
        store.listener = s
        s.channel_up()
        for second in range(60):
            now[0] = second
            await s.beat()
            await s.get()
        print(
            f"60 requests in 60 quiet seconds: {store.reads} read, age at most {s.greatest_age()}"
        )
        store.write(20)
        print(f"after a change: limit {await s.get()}, {store.reads} reads")
        now[0] += 6
        print(f"6 s without a heartbeat: age at most {s.greatest_age()}, which is too much")
        print(f"so it is read again: limit {await s.get()}, {store.reads} reads")
        s.channel_lost()
        await s.get()
        await s.get()
        print(f"two requests without a channel: {store.reads} reads")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
