"""Watch the pauses grow and shrink, then see the poller stop when nobody looks."""

from __future__ import annotations

import asyncio

from velopt.io.adaptive_poll import Poller, PollSchedule


async def _watch() -> None:
    polls = 0
    twice = asyncio.Event()

    async def check() -> bool:
        nonlocal polls
        polls += 1
        if polls == 2:
            twice.set()
        return False

    poller = Poller(check, PollSchedule(30, 600))
    running = asyncio.create_task(poller.run())
    await asyncio.sleep(0.01)
    print(f"polls while nobody watches: {polls}")
    with poller.watching():
        await asyncio.sleep(0.01)
        print(f"polls once somebody watches: {polls}")
        poller.wake()
        await twice.wait()
        print(f"polls after a wake-up, long before the pause was over: {polls}")
    running.cancel()
    await asyncio.wait({running})


def main() -> None:
    schedule = PollSchedule(1, 30, jitter=0)
    results = [True, True, *[False] * 6, True, False]
    pauses = [f"{schedule.after(found):g}{'*' if found else ''}" for found in results]
    print(f"pauses in seconds, * after a find: {', '.join(pauses)}")
    asyncio.run(_watch())


if __name__ == "__main__":
    main()
