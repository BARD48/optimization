"""Three jobs read their input in pieces, in a budget that cannot hold all of them."""

from __future__ import annotations

import asyncio

from velopt.reliability.growing_reservations import GrowingBudget


async def read(name: str, pieces: int, budget: GrowingBudget) -> None:
    async with budget.job() as job:
        for _ in range(pieces):
            await job.agrow(30)  # the next piece turned out to need 30
            print(f"{name} holds {job.held:3}, all together {budget.used:3}")
            await asyncio.sleep(0)
    print(f"{name} done")


async def run() -> None:
    budget = GrowingBudget(100, job_limit=120)
    await asyncio.wait_for(asyncio.gather(*(read(name, 4, budget) for name in "ABC")), 5)
    print(f"budget 100, most ever reserved {budget.peak}, bound {100 + 120}")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
