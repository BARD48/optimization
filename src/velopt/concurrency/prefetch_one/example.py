"""Four pages, loaded while the one before is read."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator

from velopt.concurrency.prefetch_one import Prefetcher, baseline, prefetch


async def pages() -> AsyncIterator[str]:
    for number in range(1, 9):
        await asyncio.sleep(0.04)  # load
        yield f"page {number}"


async def demonstrate() -> None:
    for name, reader in (("one by one", baseline.one_by_one), ("one ahead", prefetch)):
        started, read = time.perf_counter(), []
        async with reader(pages()) as items:
            async for page in items:
                await asyncio.sleep(0.04)  # read
                read.append(page)
                if len(read) == 4:
                    break
        taken = (time.perf_counter() - started) * 1000
        print(f"{name:10} {taken:4.0f} ms for {len(read)} pages: {', '.join(read)}")
    assert isinstance(items, Prefetcher)  # the last reader of the loop
    print(f"begun and not used: {items.discarded}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
