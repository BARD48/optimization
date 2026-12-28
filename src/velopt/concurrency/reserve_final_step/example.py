"""A run with more questions than its budget allows."""

from __future__ import annotations

import asyncio

from velopt.concurrency.reserve_final_step import Allowance, BudgetSpent, BudgetWithReserve
from velopt.concurrency.reserve_final_step.baseline import PlainBudget

QUESTIONS = ("size", "weight", "price", "colour", "maker", "age")


async def investigate(budget: BudgetWithReserve | PlainBudget) -> str:
    notes: list[str] = []

    async def work(allowance: Allowance) -> None:
        for question in QUESTIONS:
            allowance.spend()
            await asyncio.sleep(0.01)  # stands for the call
            notes.append(question)

    async def close(allowance: Allowance, cut_by: str | None) -> str:
        allowance.spend()
        await asyncio.sleep(0.01)
        return f"report on {', '.join(notes)}"

    try:
        closed = await budget.run(work, close)
    except BudgetSpent as error:
        return f"failed ({error}); {len(notes)} notes are lost"
    return closed.value + (f" (partial, cut by: {closed.cut_by})" if closed.partial else "")


def main() -> None:
    print(f"{len(QUESTIONS)} questions and a report, one call each")
    for calls in (4, 7):
        print(f"\nbudget of {calls} calls")
        print("  spend all:     ", asyncio.run(investigate(PlainBudget(calls=calls, seconds=5))))
        kept = BudgetWithReserve(calls=calls, seconds=5)
        print("  keep a reserve:", asyncio.run(investigate(kept)))


if __name__ == "__main__":
    main()
