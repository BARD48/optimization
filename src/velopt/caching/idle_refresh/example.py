"""Ten minutes in a second: who has to wait?"""

from __future__ import annotations

import asyncio

from velopt.caching.idle_refresh import IdleRefresher


async def demonstrate() -> None:
    now, busy = 0.0, False
    loads: list[str] = []

    async def load(key: str) -> str:
        loads.append(key)
        return f"{key} of minute {now / 60:.0f}"

    cache = IdleRefresher(load, is_idle=lambda: not busy, lifetime=300, clock=lambda: now)
    for minute in range(11):
        now, busy = minute * 60.0, minute in (3, 4)
        before = len(loads)
        ahead = await cache.round()
        value = await cache.get("start page")
        waited = len(loads) > before + ahead
        if minute == 0:
            await cache.get("imprint")  # asked for once and never again
        state = "busy" if busy else "idle"
        note = "loaded ahead" if ahead else "caller waited" if waited else ""
        print(f"minute {minute:2} {state}: {value:24} {note}")
    print(f"loads: {', '.join(loads)}")
    await cache.aclose()


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
