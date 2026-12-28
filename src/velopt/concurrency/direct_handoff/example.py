"""One slot, one task that waits, and one that comes back for the slot again and again."""

from __future__ import annotations

import asyncio

from velopt.concurrency.direct_handoff import HandoffSemaphore
from velopt.concurrency.direct_handoff.baseline import CountingSemaphore


async def rounds_until_served(limit: CountingSemaphore | HandoffSemaphore) -> int:
    """How often the greedy task gets the slot while the patient one is in line."""
    served = asyncio.Event()

    async def patient() -> None:
        async with limit:
            served.set()

    await limit.acquire()
    waiting = asyncio.create_task(patient())
    await asyncio.sleep(0)
    rounds = 0
    while not served.is_set() and rounds < 1000:
        limit.release()
        await limit.acquire()  # at once, as a loop over many items does
        rounds += 1
        await asyncio.sleep(0)
    limit.release()
    await waiting
    return rounds


async def show() -> None:
    print("how often a greedy task gets the slot before the one that waits:")
    print(f"  counter and wake-up: {await rounds_until_served(CountingSemaphore(1))} (stopped)")
    print(f"  direct hand-over:    {await rounds_until_served(HandoffSemaphore(1)) - 1}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
