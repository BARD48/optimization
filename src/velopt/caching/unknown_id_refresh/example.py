"""A rotation, and somebody who invents ids, on a clock that the example moves."""

from __future__ import annotations

import asyncio

from velopt.caching.unknown_id_refresh import RotatingKeys, UnknownKey


async def _run() -> None:
    now, loads, source = [0.0], [0], {"spring": "key 1"}

    async def load() -> dict[str, str]:
        loads[0] += 1
        await asyncio.sleep(0)
        return dict(source)

    async with RotatingKeys(load, pause=30, clock=lambda: now[0]) as keys:
        print(f"  0 s: {await keys.get('spring')}, {loads[0]} load")
        source["summer"] = "key 2"
        now[0] = 100
        print(f"100 s: a new id: {await keys.get('summer')}, {loads[0]} loads")
        now[0] = 200
        refused = 0
        for number in range(1000):
            try:
                await keys.get(f"invented {number}")
            except UnknownKey as error:
                refused, wait = refused + 1, error.retry_after
        print(f"200 s: {refused} invented ids, {loads[0]} loads, the next one in {wait:.0f} s")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
