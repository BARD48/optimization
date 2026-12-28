"""Which step of a small assistant causes the bill?"""

from __future__ import annotations

import asyncio

from velopt.measurement.purpose_ledger import PurposeLedger

LEDGER = PurposeLedger()


async def ask_model(question: str, pieces: int) -> None:
    """The one place where the paid service is called. It does not know why."""
    with LEDGER.call(sent=len(question)) as call:
        if "title" in question:
            await asyncio.sleep(0.002)
            call.retry()  # the first attempt was refused
        for _ in range(pieces):
            await asyncio.sleep(0.001)
            call.received(20)


async def answer(number: int) -> None:
    with LEDGER.purpose("answer"):
        with LEDGER.purpose("rank"):
            await asyncio.gather(*(ask_model("x" * 900, 1) for _ in range(8)))
        await ask_model("x" * 3000, 10)
    with LEDGER.purpose("title"):
        await ask_model("a title for " + "x" * 2500, 1)


async def serve() -> None:
    await asyncio.gather(*(answer(number) for number in range(5)))


def main() -> None:
    asyncio.run(serve())
    total = LEDGER.total()
    print(f"the bill: {total.calls} calls, {total.sent + total.received:,} characters\n")
    print("purpose         calls  retries       sent   received  first output")
    for purpose, entry in LEDGER.totals().items():
        first = f"{1000 * (entry.mean_first_output or 0):.0f} ms"
        print(
            f"{purpose:14} {entry.calls:6} {entry.retries:8} {entry.sent:10,}"
            f" {entry.received:10,} {first:>13}"
        )


if __name__ == "__main__":
    main()
