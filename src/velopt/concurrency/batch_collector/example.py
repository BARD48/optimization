"""Ten requests ask for one price each, and one of the articles does not exist."""

from __future__ import annotations

import asyncio

from velopt.concurrency.batch_collector import BatchCollector

PRICES = {number: number * 1.5 for number in range(9)}


async def fetch_prices(articles: list[int]) -> list[float | BaseException]:
    print(f"one query for articles {articles}")
    await asyncio.sleep(0.01)
    return [PRICES.get(article, KeyError(article)) for article in articles]


async def request(collector: BatchCollector[int, float], article: int) -> str:
    try:
        return f"{await collector.get(article):.2f}"
    except KeyError:
        return "unknown"


async def demonstrate() -> None:
    async with BatchCollector(fetch_prices, max_items=6, window=0.01) as collector:
        answers = await asyncio.gather(*(request(collector, article) for article in range(10)))
    print("answers:", ", ".join(answers))


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
