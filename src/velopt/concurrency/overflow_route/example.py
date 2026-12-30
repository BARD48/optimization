"""Eight calls at once, two places on the fast path, then a breakdown and its end."""

from __future__ import annotations

import asyncio

from velopt.concurrency.overflow_route import OverflowRoute

broken = False


async def fast_path(number: int) -> str:
    await asyncio.sleep(0.01)
    if broken:
        raise ConnectionError
    return "fast"


async def slow_path(number: int) -> str:
    await asyncio.sleep(0.02)
    return "slow"


async def demonstrate() -> None:
    global broken
    route = OverflowRoute(fast_path, slow_path, running=2, waiting=1, failures=2, rest=0.1)
    print("eight at once:     ", *await asyncio.gather(*(route(n) for n in range(8))))
    broken = True
    print("fast path broken:  ", *[await route(n) for n in range(4)], f"resting={route.resting}")
    broken = False
    print("repaired, resting: ", await route(0))
    await asyncio.sleep(0.12)
    print("after the rest:    ", await route(0), f"resting={route.resting}")
    print(route.counts)


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
