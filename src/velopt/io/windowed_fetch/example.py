"""Read ten objects from a store with a delay, first one by one, then with a window."""

from __future__ import annotations

import asyncio
import time
from contextlib import aclosing

from velopt.io.windowed_fetch import fetch_ordered
from velopt.io.windowed_fetch.baseline import fetch_one_by_one


async def _show() -> None:
    running = most = 0

    async def fetch(number: int) -> str:
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.02)
        running -= 1
        if number == 4:
            raise KeyError(number)
        return f"object {number}"

    for name, reader in (
        ("one by one", fetch_one_by_one(range(10), fetch)),
        ("window of 4", fetch_ordered(range(10), fetch, window=4)),
    ):
        running = most = 0
        start = time.perf_counter()
        async with aclosing(reader) as items:
            seen = [item async for item in items]
        taken = (time.perf_counter() - start) * 1000
        print(f"{name:12} {taken:5.0f} ms, at most {most} reads at once")
        print(
            f"{'':12} in order: {[item.key for item in seen]}, missing: "
            f"{[item.key for item in seen if item.missing]}"
        )


def main() -> None:
    asyncio.run(_show())


if __name__ == "__main__":
    main()
