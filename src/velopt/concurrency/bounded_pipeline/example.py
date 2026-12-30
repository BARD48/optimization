"""A fast source and slower workers, then a failure in the middle."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from velopt.concurrency.bounded_pipeline import baseline, run_pipeline


async def pages(count: int) -> AsyncIterator[int]:
    try:
        for number in range(count):
            yield number
            await asyncio.sleep(0)
    finally:
        print(f"  source closed after page {number}")


async def render(page: int) -> str:
    for _ in range(3 + page % 5):  # some pages take longer than others
        await asyncio.sleep(0)
    if page == 500:
        raise ValueError("page 500 is broken")
    return f"page {page}"


async def show() -> None:
    print("300 pages, 4 workers, a queue without a limit:")
    usual: list[str] = []
    stats = await baseline.run_pipeline(pages(300), render, usual.append)
    print(f"  up to {stats.peak_queued} pages queued, {stats.peak_open} open")
    print("the same with at most 8 queued:")
    limited: list[str] = []
    stats = await run_pipeline(pages(300), render, limited.append, workers=4, max_queued=8)
    print(f"  up to {stats.peak_queued} pages queued, {stats.peak_open} open")
    print(f"  same pages in the same order: {usual == limited}")
    print("a page that fails stops everything:")
    before = asyncio.all_tasks()
    try:
        await run_pipeline(pages(10_000), render, lambda page: None)
    except ValueError as error:
        print(f"  {error}; tasks left behind: {len(asyncio.all_tasks() - before)}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
