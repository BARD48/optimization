"""One expensive report and many cheap ones share a small cache."""

from __future__ import annotations

from velopt.caching.cost_aware_eviction import CostCache


def main() -> None:
    cache: CostCache[str, str] = CostCache(max_size=3)
    cache.set("yearly report", "...", cost=900)
    for number in range(1, 1000):
        cache.set(f"page {number}", "...", cost=20)
        if "yearly report" not in cache:
            print(f"nobody asks for the yearly report: it goes when page {number} comes")
            break
        if number in (1, 10, 40):
            print(f"after page {number}: the yearly report is still there")
    cache = CostCache(max_size=3)
    cache.set("yearly report", "...", cost=900)
    for number in range(1000):
        if number % 40 == 0:
            cache.get("yearly report")
        cache.set(f"page {number}", "...", cost=20)
    print(f"asked for now and then, it stays: {'yearly report' in cache}")
    print(cache.stats())


if __name__ == "__main__":
    main()
