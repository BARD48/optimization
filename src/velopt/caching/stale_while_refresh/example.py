"""One value over 60 seconds of a clock that the example moves itself."""

from __future__ import annotations

import asyncio

from velopt.caching.stale_while_refresh import RefreshingValue


async def _run() -> None:
    now = [0.0]
    versions = iter(range(1, 100))
    broken = [False]

    async def load() -> str:
        await asyncio.sleep(0)
        if broken[0]:
            raise ConnectionError("source is down")
        return f"version {next(versions)}"

    async with RefreshingValue(load, fresh_for=10, max_age=30, clock=lambda: now[0]) as value:
        print(f" 0 s: {await value.get()} (the first caller waits)")
        now[0] = 12
        print(f"12 s: {await value.get()} at once, a refresh starts in the background")
        await asyncio.sleep(0.001)
        print(f"12 s: {await value.get()} once that is done")
        broken[0] = True
        now[0] = 25
        await value.get()
        await asyncio.sleep(0.001)
        now[0] = 30
        print(f"30 s: {await value.get()}, although the source fails: {value.last_error}")
        now[0] = 60
        try:
            await value.get()
        except ConnectionError as error:
            print(f"60 s: too old to be used, the caller sees the error: {error}")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
