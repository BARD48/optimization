"""Three searches, of which the first takes longest."""

from __future__ import annotations

import asyncio

from velopt.concurrency.latest_only import LatestOnly, baseline


async def search(text: str, seconds: float) -> str:
    await asyncio.sleep(seconds)
    return f"results for {text!r}"


async def demonstrate() -> None:
    for name, kind in (("run all", baseline.RunAll), ("latest only", LatestOnly)):
        shown: list[str] = []
        async with kind(shown.append) as latest:
            for text, seconds in (("p", 0.09), ("py", 0.06), ("pyt", 0.03)):
                latest.submit(search, text, seconds)
                await asyncio.sleep(0.005)
            await latest.settled()
        print(f"{name}: shown one after another:")
        print(*(f"    {line}" for line in shown), sep="\n")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
