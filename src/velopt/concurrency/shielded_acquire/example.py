"""Cancel a task at each of its steps and count the leases that are never given back."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager

from velopt.concurrency.shielded_acquire import acquire_safely, baseline


class LeaseServer:
    """Grants a lease, then needs one more message in each direction."""

    def __init__(self) -> None:
        self.held = 0

    async def acquire(self) -> str:
        await asyncio.sleep(0)
        self.held += 1
        await asyncio.sleep(0)
        return "lease"

    async def release(self, lease: str) -> None:
        await asyncio.sleep(0)
        self.held -= 1


Manager = Callable[
    [Callable[[], Awaitable[str]], Callable[[str], Awaitable[None]]],
    AbstractAsyncContextManager[str],
]


async def cancel_at_each_step() -> None:
    for name, manager in (("plain await", baseline.acquire_safely), ("safely", acquire_safely)):
        leaks = []
        for step in range(8):
            server = LeaseServer()

            async def work(manager: Manager = manager, server: LeaseServer = server) -> None:
                async with manager(server.acquire, server.release):
                    await asyncio.sleep(0)

            task = asyncio.create_task(work())
            for _ in range(step):
                await asyncio.sleep(0)
            task.cancel()
            await asyncio.wait({task})
            leaks.append(server.held)
        print(f"{name:12} leases left after a cancellation at step 0 to 7: {leaks}")


def main() -> None:
    asyncio.run(cancel_at_each_step())


if __name__ == "__main__":
    main()
