"""Put small and large values into a cache of 100 entries and into one of 1 MiB."""

from __future__ import annotations

from velopt.caching.weighted_cache import WeightedCache
from velopt.caching.weighted_cache.baseline import CountedCache


def main() -> None:
    counted: CountedCache[int, bytes] = CountedCache(max_entries=100)
    weighted: WeightedCache[int, bytes] = WeightedCache(1024 * 1024, weigh=len)
    sizes = [200_000 if number % 5 == 0 else 1_000 for number in range(100)]
    for number, size in enumerate(sizes):
        counted.set(number, bytes(size))
        weighted.set(number, bytes(size))
    held = sum(len(counted.get(number)) for number in range(100))
    print(f"limit of 100 entries: {len(counted):>3} entries, {held:>9,} bytes")
    print(f"limit of 1 MiB:       {len(weighted):>3} entries, {weighted.weight:>9,} bytes")
    print(f"one value above the whole budget is stored: {weighted.set(0, bytes(2_000_000))}")
    print(f"counters: {weighted.stats()}")


if __name__ == "__main__":
    main()
