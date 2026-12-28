"""Three background calls and one request wait for the same quota."""

from __future__ import annotations

import asyncio

from velopt.concurrency.awaited_pressure import BackgroundWork, WaitLedger, background_work


async def main_async() -> None:
    ledger, quota = WaitLedger(), asyncio.Event()

    async def call() -> None:
        with ledger.waiting():
            await quota.wait()

    async def index(page: int, jobs: dict[int, BackgroundWork]) -> None:
        with background_work() as jobs[page]:
            await call()

    def show(what: str) -> None:
        print(f"{what:<34} awaited: {ledger.awaited}, unawaited: {ledger.unawaited}")

    jobs: dict[int, BackgroundWork] = {}
    async with asyncio.TaskGroup() as tasks:
        for page in range(3):
            tasks.create_task(index(page, jobs))
        await asyncio.sleep(0)
        show("three pages wait to be indexed")
        tasks.create_task(call())
        await asyncio.sleep(0)
        show("a request waits as well")
        jobs[1].promote()
        show("somebody opens page 1")
        quota.set()
    show("the quota is there again")


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
