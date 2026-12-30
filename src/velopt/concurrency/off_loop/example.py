"""Hash large blocks while another task tries to stay responsive."""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Awaitable, Callable

from velopt.concurrency.off_loop import HeavyPool, baseline, run_heavy


def digest(block: bytes) -> str:
    return hashlib.sha256(block).hexdigest()


async def longest_gap(work: Callable[[], Awaitable[list[str]]]) -> tuple[list[str], float]:
    """Run ``work`` and report the longest time in which the loop did nothing else."""
    task = asyncio.ensure_future(work())
    worst, last = 0.0, time.perf_counter()
    while not task.done():
        await asyncio.sleep(0)
        now = time.perf_counter()
        worst, last = max(worst, now - last), now
    return task.result(), worst


async def show() -> None:
    blocks = [bytes([number]) * 20_000_000 for number in range(6)]

    async def on_the_loop() -> list[str]:
        return await asyncio.gather(*(baseline.run_heavy(digest, block) for block in blocks))

    async with HeavyPool("thread", workers=3) as pool:

        async def in_threads() -> list[str]:
            return await asyncio.gather(*(run_heavy(digest, block, pool=pool) for block in blocks))

        usual, blocked = await longest_gap(on_the_loop)
        result, free = await longest_gap(in_threads)
    print("6 blocks of 20 MB; the longest time in which no other task could run:")
    print(f"  hashed on the loop: {blocked * 1000:6.1f} ms")
    print(f"  hashed in threads:  {free * 1000:6.1f} ms")
    print(f"same digests: {usual == result}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
