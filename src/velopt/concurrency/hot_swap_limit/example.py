"""Change a limit twice while thirty jobs run."""

from __future__ import annotations

import asyncio

from velopt.concurrency.hot_swap_limit import SwappableLimit


async def demonstrate() -> None:
    limit = SwappableLimit(2)

    async def job() -> None:
        async with limit:
            await asyncio.sleep(0.03)

    def show(what: str) -> None:
        print(f"{what:22} limit {limit.limit}, running {limit.running}, waiting {limit.waiting}")

    jobs = [asyncio.create_task(job()) for _ in range(30)]
    await asyncio.sleep(0.01)
    show("at the start")
    limit.resize(8)
    show("raised to 8")
    limit.resize(3)
    show("lowered to 3")
    await asyncio.sleep(0.05)
    show("a moment later")
    limit.resize(30)
    await asyncio.gather(*jobs)
    show("done")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
