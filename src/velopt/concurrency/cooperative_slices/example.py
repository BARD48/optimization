"""A long calculation next to a task that wants to run often."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable

from velopt.concurrency.cooperative_slices import baseline, sliced


def digits(number: int) -> int:
    return sum(map(int, str(number**7)))


async def turns_for_others(work: Awaitable[int]) -> tuple[int, int]:
    """The result of ``work``, and how often another task ran meanwhile."""
    task, turns = asyncio.ensure_future(work), 0
    await asyncio.sleep(0)
    while not task.done():
        turns += 1
        await asyncio.sleep(0)
    return task.result(), turns


async def plain(count: int) -> int:
    return sum(await baseline.work_through(digits, range(count)))


async def in_slices(count: int) -> int:
    total = 0
    async for number in sliced(range(count), budget=0.002):
        total += digits(number)
    return total


async def show() -> None:
    usual, none = await turns_for_others(plain(50_000))
    result, some = await turns_for_others(in_slices(50_000))
    print("50,000 numbers; turns for another task in the meantime:")
    print(f"  plain loop:           {none}")
    print(f"  slices of 2 ms:       {some}")
    print(f"same result: {usual == result}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
