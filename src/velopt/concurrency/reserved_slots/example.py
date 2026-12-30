"""Four slots, many background jobs, and an urgent request in the middle of them."""

from __future__ import annotations

import asyncio

from velopt.concurrency.reserved_slots import PriorityLimiter
from velopt.concurrency.reserved_slots.baseline import OneLimit


async def turns_until_urgent_begins(limit: OneLimit | PriorityLimiter) -> int:
    turns, begun = 0, asyncio.Event()

    async def background() -> None:
        async with limit.slot():
            for _ in range(100):
                await asyncio.sleep(0)

    async def urgent() -> None:
        async with limit.slot(urgent=True):
            begun.set()

    async with asyncio.TaskGroup() as group:
        for _ in range(20):
            group.create_task(background())
        await asyncio.sleep(0)
        group.create_task(urgent())
        while not begun.is_set():
            turns += 1
            await asyncio.sleep(0)
    return turns


async def rush(limit: PriorityLimiter) -> int:
    """Two background jobs against an endless stream of urgent work: how many get done?"""
    done, stop = 0, False

    async def urgent() -> None:
        while not stop:
            async with limit.slot(urgent=True):
                await asyncio.sleep(0)

    async def background() -> None:
        nonlocal done
        async with limit.slot():
            await asyncio.sleep(0)
        done += 1

    async with asyncio.TaskGroup() as group:
        for _ in range(8):
            group.create_task(urgent())
        await asyncio.sleep(0)
        for _ in range(2):
            group.create_task(background())
        for _ in range(500):
            await asyncio.sleep(0)
        finished = done
        stop = True
    return finished


async def show() -> None:
    print("20 background jobs of 100 turns each, 4 slots; an urgent request begins after")
    print(f"  one semaphore:     {await turns_until_urgent_begins(OneLimit(4))} turns")
    print(f"  one slot reserved: {await turns_until_urgent_begins(PriorityLimiter(4))} turns")
    strict = PriorityLimiter(4, urgent_reserved=0, background_reserved=0)
    print("8 tasks with endless urgent work; of 2 background jobs, done after 500 turns:")
    print(f"  strict priority:   {await rush(strict)}")
    print(f"  one slot reserved: {await rush(PriorityLimiter(4))}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
