"""Four heavy reports arrive just before twenty small questions."""

from __future__ import annotations

import asyncio

from velopt.concurrency.two_lanes import TooHeavy, TwoLanes
from velopt.concurrency.two_lanes.baseline import OneLane
from velopt.concurrency.two_lanes.optimized import Lane


async def visit(lanes: OneLane | TwoLanes) -> tuple[list[int], list[str]]:
    """Return the rows found, and the order in which the jobs got their answers."""
    order: list[str] = []

    async def job(name: str, rows: int, heavy: bool) -> int:
        async def read(lane: Lane) -> int:
            for done in range(rows):
                if lane == "light" and done == 20:
                    raise TooHeavy
                await asyncio.sleep(0)
            return rows

        found = await lanes.run(read, heavy=heavy)
        order.append(name)
        return found

    reports = [job("report", 2000, True) for _ in range(4)]
    questions = [job("question", 5, False) for _ in range(20)]
    surprise = job("surprise", 500, False)  # announced as a question, but it is a report
    return list(await asyncio.gather(*reports, surprise, *questions)), order


async def show() -> None:
    usual, order = await visit(OneLane(4))
    print("reports that were finished before the first question was answered:")
    print(f"  one lane of 4:  {order.index('question')}")
    lanes = TwoLanes(light=2, heavy=2)
    result, order = await visit(lanes)
    print(f"  lanes of 2 + 2: {order.index('question')}")
    print(f"moved to the heavy lane: {lanes.escalated}; same answers: {usual == result}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
