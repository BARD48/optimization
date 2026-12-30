"""A page with four inputs: two at once, one that needs the first, and one that fails."""

from __future__ import annotations

import asyncio
import time

from velopt.concurrency.early_start import baseline, start_early


async def load(name: str, seconds: float) -> str:
    await asyncio.sleep(seconds)
    if name == "advert":
        raise ConnectionError("no advert today")
    return name


async def demonstrate() -> None:
    for name, scope in (
        ("one after another", baseline.one_after_another),
        ("started early", start_early),
    ):
        started = time.perf_counter()
        async with scope() as early:
            user = early.start(load("user", 0.05))
            news = early.start(load("news", 0.10))
            advert = early.optional(load("advert", 0.05), default="-")
            orders = early.start(load(f"orders of {await user}", 0.05))
            page = [await user, await news, await advert, await orders]
        print(f"{name:18} {(time.perf_counter() - started) * 1000:4.0f} ms  {page}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
