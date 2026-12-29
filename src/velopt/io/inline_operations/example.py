"""A sentence with a sum in it, cut in the middle of the marker."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

from velopt.io.inline_operations import InlineOperations


async def _write() -> AsyncIterator[str]:
    for chunk in ("Seventeen boxes of 23 are {", "{=17*2", "3}} pieces."):
        yield chunk


async def _read() -> None:
    relay = InlineOperations()
    async with aclosing(relay.stream(_write)) as text:
        async for piece in text:
            print(repr(piece))
    print("runs:", relay.usage.runs, "computed:", relay.usage.computed)


def main() -> None:
    asyncio.run(_read())


if __name__ == "__main__":
    main()
