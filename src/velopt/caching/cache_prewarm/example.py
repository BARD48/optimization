"""Two runs of a small service. The second one starts with what the first one used most."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from velopt.caching.cache_prewarm import Prewarmer


async def run(path: Path, requests: list[str], label: str) -> None:
    cache: dict[str, str] = {}

    async def load(key: str) -> str:
        await asyncio.sleep(0)
        return cache.setdefault(key, key.upper())

    async with Prewarmer(path, load, max_keys=3, per_second=1000) as warmer:
        await warmer.finished()  # only for the example; a service serves requests meanwhile
        print(f"{label}: {warmer.loaded} loaded, {warmer.failed} failed, warm: {sorted(cache)}")
        for key in requests:
            warmer.used(key)
            await load(key)


def main() -> None:
    first = ["news"] * 5 + ["prices"] * 3 + ["help", "news", "about", "help"]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "warm-keys.json")
        asyncio.run(run(path, first, "first run "))
        print(f"saved: {path.read_text()}")
        asyncio.run(run(path, ["prices"], "second run"))
        path.write_text('{"format": 1, "keys": ["ne')
        asyncio.run(run(path, [], "damaged   "))


if __name__ == "__main__":
    main()
