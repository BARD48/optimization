"""A search answer with a fast, a slow and a broken extra."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from contextlib import aclosing
from typing import Any

from velopt.concurrency.respond_then_refine import refining


def page(found: Mapping[str, Any]) -> str:
    text = "3 results"
    for name in ("spelling", "related"):
        if name in found:
            text += f", {name}: {found[name]}"
    return text


async def main_async() -> None:
    async def spelling() -> str:
        return "ok"

    async def related() -> str:
        await asyncio.sleep(0.2)
        return "maps, atlases"

    async def advert() -> str:
        raise ConnectionError("no answer")

    extras = {"spelling": spelling, "related": related, "advert": advert}
    loop = asyncio.get_running_loop()
    began = loop.time()
    results = refining(
        page,
        extras,
        patience=0.05,
        on_error=lambda name, error: print(f"(reported, not shown: {name}: {error})"),
    )
    async with aclosing(results):
        async for result in results:
            kind = "final" if result.final else "first"
            print(f"{(loop.time() - began) * 1000:4.0f} ms  {kind}: {result.value}")


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
