"""Deposits to several accounts: one lock for all of them against one for each."""

from __future__ import annotations

import asyncio
import time

from velopt.concurrency.keyed_lock import AsyncKeyedLock, baseline


async def deposit_all(locks: AsyncKeyedLock | baseline.AsyncGlobalLock) -> tuple[dict, float]:
    balances = dict.fromkeys(range(10), 0)

    async def deposit(account: int) -> None:
        async with locks.hold(account):
            before = balances[account]
            await asyncio.sleep(0.002)  # read, wait, write: wrong without a lock
            balances[account] = before + 1

    start = time.perf_counter()
    await asyncio.gather(*(deposit(number % 10) for number in range(40)))
    return balances, time.perf_counter() - start


async def show() -> None:
    usual, slow = await deposit_all(baseline.AsyncGlobalLock())
    locks = AsyncKeyedLock()
    keyed, quick = await deposit_all(locks)
    print("40 deposits to 10 accounts")
    print(f"one lock:         {slow * 1000:6.1f} ms")
    print(f"a lock for each:  {quick * 1000:6.1f} ms")
    print(f"same balances: {usual == keyed}, keys left in the table: {len(locks)}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
