"""Fill both caches with keys that are asked for once, and see what stays in memory."""

from __future__ import annotations

from velopt.caching.ttl_cache import TTLCache
from velopt.caching.ttl_cache.baseline import DictCache


def main() -> None:
    now = [0.0]
    plain: DictCache[int, str] = DictCache(ttl=60, clock=lambda: now[0])
    bounded: TTLCache[int, str] = TTLCache(max_entries=100, ttl=60, clock=lambda: now[0])
    for second in range(5_000):
        now[0] = float(second)
        plain.set(second, "x")
        bounded.set(second, "x")
    print("5,000 keys, one a second, each valid for 60 seconds, none read again")
    print(f"dictionary: {len(plain):>5} entries held")
    print(f"TTLCache:   {len(bounded):>5} entries held")

    missing = object()
    bounded.set(1, None)  # type: ignore[arg-type]
    print(f"a stored None is found: {bounded.get(1, missing) is None}")
    now[0] += 60
    print(f"after its lifetime it is gone: {bounded.get(1, missing) is missing}")
    print(f"counters: {bounded.stats()}")


if __name__ == "__main__":
    main()
