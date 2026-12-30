"""A guess from an old index against a full search."""

from __future__ import annotations

import asyncio
import time

from velopt.concurrency.race_cheap_path import baseline, race_verified

SHELF = {"atlas": 4, "bible": 9, "cookbook": 2}
OLD_INDEX = {"atlas": 4, "bible": 7}


async def demonstrate() -> None:
    for book in SHELF:

        async def guess(book: str = book) -> tuple[str, int]:
            await asyncio.sleep(0.02)
            return book, OLD_INDEX[book]  # may be out of date, or a KeyError

        async def search(book: str = book) -> tuple[str, int]:
            await asyncio.sleep(0.08)
            return book, SHELF[book]

        def is_there(place: tuple[str, int]) -> bool:
            return SHELF[place[0]] == place[1]

        for name, way in (("in turn", baseline.race_verified), ("race", race_verified)):
            started = time.perf_counter()
            found = await way(guess, search, is_there)
            taken = (time.perf_counter() - started) * 1000
            print(f"{book:9} {name:8} shelf {found[1]} after {taken:4.0f} ms")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
