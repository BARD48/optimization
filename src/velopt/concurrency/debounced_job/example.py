"""Five commits to two collections, one of them while the job is running."""

from __future__ import annotations

import asyncio
import time

from velopt.concurrency.debounced_job import DebouncedJob


async def demonstrate() -> None:
    started = time.monotonic()
    commits = {"books": 0, "films": 0}

    def say(text: str) -> None:
        print(f"{(time.monotonic() - started) * 1000:4.0f} ms  {text}")

    async def rebuild(name: str) -> None:
        say(f"rebuild {name} with {commits[name]} commits")
        await asyncio.sleep(0.05)

    async with DebouncedJob(rebuild, window=0.1) as job:
        for name, pause in (
            ("books", 0.02),
            ("books", 0.02),
            ("films", 0.02),
            ("books", 0.07),
            ("books", 0.0),  # while books is being rebuilt: one more run
        ):
            commits[name] += 1
            say(f"commit to {name}")
            job.event(name)
            await asyncio.sleep(pause)
        say("closing, which runs what is still waiting")
    say("closed")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
