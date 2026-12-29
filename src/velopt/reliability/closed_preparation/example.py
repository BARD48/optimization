"""A writer that plans without end is stopped, its plan closed, and asked to go on."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

from velopt.reliability.closed_preparation import PreparationReport, close_preparation


async def write(with_plan: bool) -> AsyncIterator[str]:
    if with_plan:
        yield "<plan>"
        for number in range(1, 10**6):
            yield f"idea {number}; "
    yield "A short answer."


async def go_on(partial: str) -> AsyncIterator[str]:
    print(f"  continuing from: {partial!r}")
    yield "A short answer that uses idea 1."


async def demonstrate() -> None:
    report = PreparationReport()
    answer = close_preparation(
        write,
        go_on,
        opening="<plan>",
        closing="</plan>",
        note="enough planned.",
        phase_size=40,
        report=report,
    )
    async with aclosing(answer):
        print("".join([piece async for piece in answer]))
    print(report.cut, [(call.kind, call.received) for call in report.calls])


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
