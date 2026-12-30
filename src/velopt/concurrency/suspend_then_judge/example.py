"""An answer is spoken; a cough suspends it for a moment, "stop" ends it."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

from velopt.concurrency.suspend_then_judge import SuspendThenJudge


async def _speak() -> AsyncIterator[str]:
    for word in ("the", "train", "leaves", "at", "nine"):
        await asyncio.sleep(0.02)
        yield word


async def _is_meant(sound: str) -> bool:
    await asyncio.sleep(0.03)
    return "stop" in sound


async def _listen() -> None:
    control: SuspendThenJudge[str] = SuspendThenJudge(_is_meant, limit=0.5)
    async with aclosing(control.deliver(_speak())) as words:
        count = 0
        async for word in words:
            print(word)
            count += 1
            if count == 2:
                control.signal("cough")
                control.end_signal()
            if count == 5:
                control.signal("stop")
    print("cancelled:", control.cancelled, control.counts)


def main() -> None:
    asyncio.run(_listen())


if __name__ == "__main__":
    main()
