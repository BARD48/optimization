"""Requests that end in all possible ways, and what the books say."""

from __future__ import annotations

import asyncio
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

from velopt.reliability.outcome_ledger import OutcomeLedger


async def answer(ledger: OutcomeLedger, question: str) -> AsyncIterator[str]:
    with ledger.open(question) as entry:
        for word in ("a", "long", "answer"):
            entry.add_cost(2)
            if question == "broken":
                raise ValueError("no such page")
            await asyncio.sleep(0.01)
            yield word


async def ask(ledger: OutcomeLedger, question: str) -> None:
    async for _ in answer(ledger, question):
        pass


async def requests(ledger: OutcomeLedger) -> None:
    await ask(ledger, "ordinary")
    await asyncio.gather(ask(ledger, "broken"), return_exceptions=True)

    impatient = asyncio.create_task(ask(ledger, "impatient"))
    await asyncio.sleep(0.005)
    impatient.cancel()
    await asyncio.gather(impatient, return_exceptions=True)

    with ledger.open("report in the background") as entry:
        entry.caller_left()
        print("while it runs:", ledger.running())
        entry.add_cost(10)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "ledger.sqlite")
        ledger = OutcomeLedger(path, instance="worker-1")
        asyncio.run(requests(ledger))
        ledger.open("in progress when the process died").add_cost(4)
        ledger.close()

        ledger = OutcomeLedger(path, instance="worker-1")
        print("found at the next start:", ledger.found_open)
        for outcome, total in sorted(ledger.totals().items()):
            print(f"{outcome:>9}: {total.entries} with a cost of {total.cost:g}")
        ledger.close()


if __name__ == "__main__":
    main()
