"""Leave a stream early, once with a bare loop and once with a closing one."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from velopt.io.close_cut_stream import closing_stream


async def _rows(name: str, log: list[str]) -> AsyncIterator[int]:
    log.append(f"{name}: connection opened")
    try:
        for number in range(1_000_000):
            yield number
    finally:
        log.append(f"{name}: connection closed")


async def _show() -> None:
    log: list[str] = []
    bare = _rows("bare loop", log)
    async for number in bare:
        if number == 2:
            break
    log.append("bare loop: the reader has left")

    async with closing_stream(_rows("closing", log)) as rows:
        async for number in rows:
            if number == 2:
                break
    log.append("closing: the reader has left")
    print("\n".join(log))
    await bare.aclose()  # type: ignore[attr-defined]
    print(f"only when closed by hand -> {log[-1]}")


def main() -> None:
    asyncio.run(_show())


if __name__ == "__main__":
    main()
