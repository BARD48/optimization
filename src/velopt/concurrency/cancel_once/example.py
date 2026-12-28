"""Stop a worker that needs a moment to save its state."""

from __future__ import annotations

import asyncio

from velopt.concurrency.cancel_once import baseline, stop_task


async def worker(saved: list[str]) -> None:
    try:
        await asyncio.Event().wait()
    finally:
        for part in ("header", "body", "index"):
            await asyncio.sleep(0.03)
            saved.append(part)


async def compare() -> None:
    for name, stop in (("cancel in a loop", baseline.stop_task), ("cancel once", stop_task)):
        saved: list[str] = []
        task = asyncio.create_task(worker(saved))
        await asyncio.sleep(0)
        result = await stop(task, grace=1)
        print(f"{name:17} cancels={result.cancels} saved before it ended: {saved}")


def main() -> None:
    asyncio.run(compare())


if __name__ == "__main__":
    main()
