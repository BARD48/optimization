"""Requests that return at once and leave work behind in two places."""

from __future__ import annotations

import asyncio

from velopt.measurement.idle_between_arms import StillBusy, wait_until_idle_async


async def compare() -> None:
    queue: asyncio.Queue[float] = asyncio.Queue()
    working = 0
    done = 0.0

    async def worker() -> None:
        nonlocal working, done
        while True:
            seconds = await queue.get()
            working += 1
            await asyncio.sleep(seconds)
            done += seconds
            working -= 1

    probes = {"queue": queue.qsize, "jobs in progress": lambda: working}
    task = asyncio.create_task(worker())
    for name, seconds in (("heavy", 0.03), ("light", 0.002)):
        done = 0.0
        for _ in range(5):
            queue.put_nowait(seconds)
        print(f"arm {name}: 5 requests returned, background work done so far: {done:.3f} s")
        await wait_until_idle_async(probes, interval=0.005)
        print(f"  idle again; all of its work counted here: {done:.3f} s")

    queue.put_nowait(60)
    try:
        await wait_until_idle_async(probes, interval=0.01, timeout=0.1)
    except StillBusy as error:
        print("a job that hangs:", ", ".join(error.busy), "still busy; the next arm must not start")
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


def main() -> None:
    asyncio.run(compare())


if __name__ == "__main__":
    main()
