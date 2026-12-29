"""An answer that needs a search first; the person hears what is going on."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

from velopt.concurrency.interim_notice import InterimNotices, Notice


async def _statement(step: str) -> str:
    await asyncio.sleep(0.02)
    return f"I am {step}."


async def _answer(notices: InterimNotices) -> AsyncIterator[str]:
    notices.step("searching the timetable")
    await asyncio.sleep(0.15)
    notices.step("comparing the connections")
    await asyncio.sleep(0.15)
    yield "The train at nine is the quickest."


async def _listen() -> None:
    notices = InterimNotices(_statement, after=0.08, ask_after=0.02, gap=0.12)
    async with aclosing(notices.watch(_answer(notices))) as stream:
        async for item in stream:
            if isinstance(item, Notice):
                print(f"(notice) {item.text}")
            else:
                print(item)
    print(notices.counts)


def main() -> None:
    asyncio.run(_listen())


if __name__ == "__main__":
    main()
