"""A request with a deadline starts work that takes longer than the request."""

from __future__ import annotations

import asyncio
from contextvars import ContextVar

from velopt.concurrency.detached_scope import DetachedOwner, baseline, run_detached

deadline: ContextVar[float | None] = ContextVar("deadline", default=None)
request_id: ContextVar[str] = ContextVar("request_id", default="none")


async def make_thumbnails() -> str:
    for page in range(3):
        await asyncio.sleep(0.02)
        ends = deadline.get()
        if ends is not None and asyncio.get_running_loop().time() > ends:
            return f"request {request_id.get()}: gave up on page {page + 1} of 3"
    return f"request {request_id.get()}: 3 pages done"


async def main_async() -> None:
    async with DetachedOwner("thumbnails", limit=10, seconds=5) as owner:

        async def request(detached: bool) -> asyncio.Task[str]:
            deadline.set(asyncio.get_running_loop().time() + 0.03)
            request_id.set("A7")
            if detached:
                return run_detached(make_thumbnails, owner=owner, keep=[request_id])
            return baseline.run_in_background(make_thumbnails(), set())

        for detached in (False, True):
            task = await asyncio.create_task(request(detached))
            print(f"{'detached' if detached else 'inherited':<10} {await task}")
        print(f"{owner.name}: {owner.counts.started} started, {owner.counts.done} done")


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
