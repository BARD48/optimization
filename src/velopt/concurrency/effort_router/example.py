"""Find out how sure is sure enough, then route some requests."""

from __future__ import annotations

import asyncio
from collections import Counter

from velopt.concurrency.effort_router import Effort, calibrate_routes, choose_effort


async def decide(question: str) -> tuple[Effort, float]:
    """A stand-in for a small model or a handful of rules."""
    words = question.split()
    if question.lower() in {"thanks", "hello"}:
        return Effort.NONE, 0.99
    if "compare" in words or "why" in words:
        return Effort.DEEP, 0.9
    return Effort.LIGHT, 1 - len(words) / 10


EXAMPLES = [
    ("thanks", Effort.NONE),
    ("opening hours", Effort.LIGHT),
    ("price of a day ticket", Effort.LIGHT),
    ("why is the museum closed", Effort.DEEP),
    ("which day is best for a visit with children", Effort.DEEP),
]


async def main_async() -> None:
    found = await calibrate_routes(EXAMPLES, decide, bound=0.0)
    print(f"sure enough from {found.sure:.2f}, spares {found.spared:.0%} of the examples")
    shares: Counter[str] = Counter()
    for question in ("hello", "phone number", "compare both tickets", "tell me what to see there"):
        effort = await choose_effort(question, decide, sure=found.sure, shares=shares)
        print(f"{question:<26} {effort.name}")
    print(dict(shares))


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
