"""Ten calls to a dependency that hangs, then one to a healthy one."""

from __future__ import annotations

import asyncio

from velopt.concurrency.bulkheads import Bulkheads
from velopt.concurrency.bulkheads.baseline import OnePool


async def outcome(limits: Bulkheads | OnePool) -> str:
    async def call(dependency: str, seconds: float) -> None:
        async with limits.slot(dependency):
            await asyncio.sleep(seconds)

    hanging = [asyncio.create_task(call("reports", 60)) for _ in range(10)]
    await asyncio.sleep(0)
    try:
        async with asyncio.timeout(0.2):
            await call("prices", 0.01)
        return "prices answered"
    except TimeoutError:
        return "prices timed out, without having been asked"
    finally:
        if isinstance(limits, Bulkheads):
            print(f"  (running, waiting) calls: {limits.in_use()}")
        for task in hanging:
            task.cancel()
        await asyncio.wait(hanging)


async def main_async() -> None:
    print("one pool of 4 slots:")
    print(" ", await outcome(OnePool(4)))
    print("4 slots, at most 3 for each dependency:")
    print(" ", await outcome(Bulkheads(4, share=3)))


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
