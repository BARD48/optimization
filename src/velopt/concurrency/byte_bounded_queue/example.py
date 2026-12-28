"""The same items through a queue that counts them and one that weighs them."""

from __future__ import annotations

import asyncio

from velopt.concurrency.byte_bounded_queue import ByteQueue, baseline

SIZES = [100, 200, 90_000, 80_000, 300, 250_000, 100, 70_000, 400, 500]


async def fill(queue: ByteQueue[bytes] | baseline.CountQueue[bytes]) -> tuple[int, int]:
    most, total = 0, 0

    async def produce() -> None:
        nonlocal most
        for size in SIZES:
            await queue.put(bytes(size))
            most = max(most, queue.held_bytes)

    producer = asyncio.create_task(produce())
    for _ in SIZES:
        await asyncio.sleep(0.002)
        total += len(await queue.get())
    await producer
    return most, total


async def demonstrate() -> None:
    for name, queue in (
        ("at most 8 items", baseline.CountQueue[bytes](max_items=8)),
        ("and 100,000 bytes", ByteQueue[bytes](max_items=8, max_bytes=100_000)),
    ):
        most, total = await fill(queue)
        print(f"{name:18} passed {total:,} bytes, held up to {most:,}")
    print("the one item of 250,000 bytes went through alone")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
