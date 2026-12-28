"""Watch the limit fall when the service gets smaller and rise again afterwards."""

from __future__ import annotations

import asyncio

from velopt.concurrency.adaptive_limit import AdaptiveLimit, LimitControl


class Service:
    def __init__(self) -> None:
        self.capacity, self.running = 12, 0

    async def ask(self) -> bool:
        self.running += 1
        try:
            fits = self.running <= self.capacity
            await asyncio.sleep(0.001)
            return fits
        finally:
            self.running -= 1


async def demonstrate() -> None:
    service = Service()
    gate = AdaptiveLimit(LimitControl(10, ceiling=50, window=0.02))

    async def client(stop: asyncio.Event) -> None:
        while not stop.is_set():
            async with gate.slot() as slot:
                slot.overloaded = not await service.ask()

    stop = asyncio.Event()
    clients = [asyncio.create_task(client(stop)) for _ in range(60)]
    for capacity in (12, 4, 30):
        service.capacity = capacity
        await asyncio.sleep(0.4)
        print(f"the service takes {capacity:2} calls at a time, the limit is now {gate.limit}")
    stop.set()
    await asyncio.gather(*clients)


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
