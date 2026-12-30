"""Run small and large jobs together under one budget."""

from __future__ import annotations

import asyncio

from velopt.reliability.memory_admission import BudgetFull, MemoryBudget

MIB = 1024 * 1024


async def show() -> None:
    budget = MemoryBudget(100 * MIB)
    started: list[str] = []

    async def job(name: str, mib: int) -> None:
        async with budget.reserve(mib * MIB):
            started.append(name)
            print(f"{name:<9} starts, {budget.used // MIB:>3} of 100 MiB reserved")
            await asyncio.sleep(0.01)

    sizes = {"small-1": 20, "large-1": 70, "large-2": 60, "small-2": 20, "too large": 300}
    await asyncio.gather(*(job(name, mib) for name, mib in sizes.items()))
    print(f"order kept: {started == list(sizes)}, peak {budget.peak // MIB} MiB")

    async with budget.reserve(50 * MIB) as held:
        try:
            async with budget.reserve(80 * MIB, timeout=0):
                print("not reached")
        except BudgetFull as refusal:
            print(f"refused: {refusal}")
        held.resize(10 * MIB)  # the real size turned out smaller
        async with budget.reserve(80 * MIB, timeout=0):
            print(f"after the correction it fits: {budget.used // MIB} MiB reserved")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
