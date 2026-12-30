"""A writer that likes to plan, asked for two texts."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing

from velopt.reliability.first_output_budget import first_within


def writer(plans: int) -> Callable[[bool], AsyncIterator[str]]:
    async def stream(with_planning: bool) -> AsyncIterator[str]:
        for number in range(plans if with_planning else 0):
            await asyncio.sleep(0.01)
            yield f"plan: idea {number}"
        for word in ("Dear", "guests,", "welcome!"):
            await asyncio.sleep(0.01)
            yield word

    return stream


async def main_async() -> None:
    for plans in (3, 1000):
        print(f"{plans} ideas before the first word:")
        words = first_within(
            writer(plans),
            lambda item: not item.startswith("plan:"),
            first_seconds=0.3,
            total_seconds=5,
            on_retry=lambda cut: print(f"  ({cut}; again without planning)"),
        )
        async with aclosing(words):
            print("  " + " ".join([word async for word in words]))


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
