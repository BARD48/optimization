"""Forty callers ask three questions at the same moment."""

from __future__ import annotations

import asyncio
from functools import partial

from velopt.caching.single_flight import SingleFlight
from velopt.caching.single_flight.baseline import EachForItself


async def _serve(
    flights: EachForItself[str, str] | SingleFlight[str, str],
) -> tuple[list[str], int]:
    runs = 0

    async def query(name: str) -> str:
        nonlocal runs
        runs += 1
        await asyncio.sleep(0.01)
        return f"answer to {name}"

    questions = [f"question {number % 3}" for number in range(40)]
    answers = await asyncio.gather(*(flights.do(q, partial(query, q)) for q in questions))
    return answers, runs


async def _leaving() -> str:
    flights: SingleFlight[str, str] = SingleFlight()
    release = asyncio.Event()

    async def slow() -> str:
        await release.wait()
        return "finished"

    first = asyncio.create_task(flights.do("k", slow))
    second = asyncio.create_task(flights.do("k", slow))
    await asyncio.sleep(0)
    first.cancel()
    await asyncio.wait({first})
    release.set()
    return await second


def main() -> None:
    usual, usual_runs = asyncio.run(_serve(EachForItself()))
    shared, shared_runs = asyncio.run(_serve(SingleFlight()))
    print("40 callers, 3 different questions, all at once")
    print(f"everyone computes: {usual_runs:>2} queries")
    print(f"single flight:     {shared_runs:>2} queries")
    print(f"same answers: {usual == shared}")
    print(f"the first caller is cancelled, the second gets: {asyncio.run(_leaving())}")


if __name__ == "__main__":
    main()
