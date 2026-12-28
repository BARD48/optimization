"""Follow links about gardens, with a budget of four pages."""

from __future__ import annotations

import asyncio

from velopt.concurrency.best_first_budget import baseline, explore

LINKS = {
    "home": ["contact", "news", "garden", "jobs"],
    "garden": ["garden/roses", "garden/tools", "home"],
    "garden/roses": ["garden/roses/pruning"],
    "news": ["news/2020", "news/2021"],
}


async def fetch(page: str) -> list[str]:
    await asyncio.sleep(0)
    return LINKS.get(page, [])


def about_gardens(page: str) -> float:
    return page.count("garden") + page.count("roses")


async def demonstrate() -> None:
    for name, search in (("breadth first", baseline.explore), ("best first", explore)):
        found = await search(["home"], fetch, about_gardens, budget=4)
        print(f"{name:13} {' > '.join(found.visited)}  ({found.stopped})")
    everything = await explore(["home"], fetch, about_gardens, budget=100)
    print(f"with a budget that suffices: {len(everything.visited)} pages, {everything.stopped}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
