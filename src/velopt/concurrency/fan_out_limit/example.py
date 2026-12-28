"""Calls to a small service: how many arrive at once, and what a failure leaves running."""

from __future__ import annotations

import asyncio

from velopt.concurrency.fan_out_limit import baseline, gather_limited


class Service:
    """Counts the calls that are open at the same time."""

    def __init__(self, broken: int | None = None) -> None:
        self.broken, self.open, self.most = broken, 0, 0

    async def ask(self, number: int) -> int:
        self.open += 1
        self.most = max(self.most, self.open)
        try:
            await asyncio.sleep(0.001)
            if number == self.broken:
                raise ConnectionError(f"call {number} failed")
            await asyncio.sleep(0.001)
            return number * number
        finally:
            self.open -= 1


async def show() -> None:
    service = Service()
    usual = await baseline.gather_all(service.ask, range(200))
    print(f"gather:         {service.most} calls open at once")
    service = Service()
    limited = await gather_limited(service.ask, range(200), limit=10)
    print(f"gather_limited: {service.most} calls open at once, same results: {usual == limited}")

    service = Service(broken=3)
    try:
        await baseline.gather_all(service.ask, range(200))
    except ConnectionError as error:
        print(f"gather:         {error}, {service.open} other calls still running")
    await asyncio.sleep(0.05)
    service = Service(broken=3)
    try:
        await gather_limited(service.ask, range(200), limit=10)
    except ConnectionError as error:
        print(f"gather_limited: {error}, {service.open} other calls still running")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
