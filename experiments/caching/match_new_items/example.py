"""A new item enters one of two rankings; and a score for which the idea fails."""

from __future__ import annotations

from experiments.caching.match_new_items import RankingCache


def main() -> None:
    items = {1: {"pump": 5, "hose": 1}, 2: {"pump": 3}, 3: {"hose": 4}, 4: {"hose": 2}}

    def score(query: str, item: dict[str, int]) -> float | None:
        return item.get(query)

    def search(query: str) -> list[tuple[int, float]]:
        print(f"  search for {query}")
        found = [(number, item[query]) for number, item in items.items() if query in item]
        return sorted(found, key=lambda hit: (-hit[1], hit[0]))[:2]

    cache: RankingCache[str, dict[str, int]] = RankingCache(score, k=2)
    for query in ("pump", "hose"):
        print(f"{query}: {cache.get(query, search)}")
    items[5] = {"pump": 4, "hose": 1}
    print(f"item 5 arrives; rankings it can enter: {cache.added(5, items[5])}")
    for query in ("pump", "hose"):
        print(f"{query}: {cache.get(query, search)}")

    print("With rare words counting more, a new item changes the scores of the old ones:")
    holders = {"pump": 1, "hose": 1}
    for moment in ("before", "after"):
        old = {"A (pump twice)": 2 / holders["pump"], "B (hose once)": 1 / holders["hose"]}
        order = sorted(old, key=lambda name: -old[name])
        print(f"  {moment}: {' > '.join(order)}")
        holders["pump"] += 2  # two new items about pumps, both too weak to enter


if __name__ == "__main__":
    main()
