"""Five watchers of one job, each with a timer of its own and all with one poll."""

from __future__ import annotations

import asyncio

from velopt.concurrency.shared_poll import SharedPoller
from velopt.concurrency.shared_poll.baseline import OwnPoller


async def watch_together(kind: type[SharedPoller[str]] | type[OwnPoller[str]]) -> tuple[int, int]:
    """Polls made for five watchers that look three times each, and what a sixth one saw."""
    polls = 0

    async def poll() -> str:
        nonlocal polls
        polls += 1
        return f"state {polls}"

    poller = kind(poll, 0.02)

    async def watcher() -> None:
        async with poller.watch() as states:
            for _ in range(3):
                await states.next()

    await asyncio.gather(*(watcher() for _ in range(5)))
    during = polls
    await asyncio.sleep(0.1)
    return during, polls - during


def main() -> None:
    print("five watchers look at the same source three times each")
    kinds: list[tuple[str, type[OwnPoller[str]] | type[SharedPoller[str]]]]
    kinds = [("a timer for each", OwnPoller), ("one poll for all", SharedPoller)]
    for name, kind in kinds:
        during, after = asyncio.run(watch_together(kind))
        print(f"{name}: {during:2} polls, and {after} after the last watcher left")


if __name__ == "__main__":
    main()
