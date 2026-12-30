"""Listen to a stream that thinks for a while before its last item."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

from velopt.io.stream_heartbeat import with_heartbeat


async def _answer() -> AsyncIterator[str]:
    yield "data: one moment\n\n"
    await asyncio.sleep(0.25)
    yield "data: here is the result\n\n"


async def _listen() -> None:
    beats = 0
    async with aclosing(with_heartbeat(_answer(), 0.05, ": still here\n\n")) as stream:
        async for piece in stream:
            if piece.startswith(":"):
                beats += 1
                print(f"  {piece.strip()}")
            else:
                print(piece.strip())
    print(f"the line was never silent for long: {beats > 0}")


def main() -> None:
    asyncio.run(_listen())


if __name__ == "__main__":
    main()
