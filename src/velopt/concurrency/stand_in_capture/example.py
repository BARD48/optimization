"""Sentences arrive while the good model is still loading."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from velopt.concurrency.stand_in_capture import StandInCapture


async def _rough(text: str) -> str:
    await asyncio.sleep(0.01)
    return f"{text} (rough)"


async def _load() -> Callable[[str], Awaitable[str]]:
    await asyncio.sleep(0.05)

    async def good(text: str) -> str:
        await asyncio.sleep(0.01)
        return f"{text} (good)"

    return good


async def _listen() -> None:
    async with StandInCapture(_rough, _load) as capture:
        results = []
        for number in range(6):
            results.append(capture.put(f"sentence {number}"))
            await asyncio.sleep(0.02)
        for result in await asyncio.gather(*results):
            print(result.value)
    print(capture.counts)


def main() -> None:
    asyncio.run(_listen())


if __name__ == "__main__":
    main()
