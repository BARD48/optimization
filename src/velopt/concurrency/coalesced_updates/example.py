"""A counter that changes a hundred times and is shown a few times."""

from __future__ import annotations

import asyncio

from velopt.concurrency.coalesced_updates import Coalescer


async def demonstrate() -> None:
    shown: list[int] = []

    async def show(value: int) -> None:
        shown.append(value)
        if len(shown) == 2:
            raise ConnectionError("the display was away for a moment")

    errors: list[Exception] = []
    async with Coalescer(show, interval=0.05, on_error=errors.append) as display:
        for value in range(1, 101):
            display.update(value)
            await asyncio.sleep(0.001)
    print(f"100 updates, {len(shown)} deliveries: {shown}")
    print(f"the last one is the final state: {shown[-1] == 100}")
    print(f"errors, none of which stopped it: {errors}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
