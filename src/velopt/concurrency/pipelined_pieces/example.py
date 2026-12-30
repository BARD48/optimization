"""Sentences of a text that is still being written go to a slow translator."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from velopt.concurrency.pipelined_pieces import Correction, PieceStream

TEXT = "It works. The first sentence is on its way already. The second one follow"


async def write() -> AsyncIterator[str | Correction]:
    for word in TEXT.split(" "):
        await asyncio.sleep(0.01)
        yield word + " "
    print("    (the writer corrects its last word)")
    yield Correction(len(TEXT), "s it. And this is ")
    await asyncio.sleep(0.1)
    print("    (the writer is done)")
    yield "the end"


async def translate(piece: str) -> str:
    await asyncio.sleep(0.02)
    return piece.upper()


async def demonstrate() -> None:
    async for piece in PieceStream(translate, hold=0.05).over(write()):
        print(piece.result)


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
