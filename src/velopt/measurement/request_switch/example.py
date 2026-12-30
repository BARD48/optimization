"""One server, two ways to sort, and requests that say which one they want."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from velopt.measurement.request_switch import Switchable


def by_score(rows: list[tuple[str, float]]) -> list[str]:
    return [name for name, score in sorted(rows, key=lambda row: -row[1])]


def by_name(rows: list[tuple[str, float]]) -> list[str]:
    return sorted(name for name, _ in rows)


ORDER: Switchable[Callable[[list[tuple[str, float]]], list[str]]] = Switchable(
    "order", {"score": by_score, "name": by_name}, default="score"
)


async def search() -> list[str]:
    """Deep inside of the program; it does not know about requests."""
    await asyncio.sleep(0)
    return ORDER.current()([("pear", 0.4), ("apple", 0.2), ("fig", 0.9)])


async def handle(header: str | None) -> str:
    with ORDER.use(header) as used:
        rows = await search()
        return f"asked for {header!r:8} used {used:6} {rows}"


async def serve() -> None:
    headers = ["name", "score", None, "nmae", "name"]
    for line in await asyncio.gather(*(handle(header) for header in headers)):
        print(line)


def main() -> None:
    asyncio.run(serve())
    print("requests per variant:", ORDER.counts(), "- asked for an unknown one:", ORDER.unknown)


if __name__ == "__main__":
    main()
