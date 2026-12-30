"""Five popular items, and then a pass over a hundred others."""

from __future__ import annotations

from velopt.caching.frequency_admission import FrequencyCache
from velopt.caching.frequency_admission.baseline import RecencyCache


def main() -> None:
    popular = ["home", "news", "search", "prices", "contact"]
    caches: list[tuple[str, RecencyCache[str, str] | FrequencyCache[str, str]]]
    caches = [("recency", RecencyCache(10)), ("frequency", FrequencyCache(10))]
    for name, cache in caches:

        def ask(key: str, cache: RecencyCache[str, str] | FrequencyCache[str, str] = cache) -> bool:
            found = cache.get(key) is not None
            if not found:
                cache.set(key, f"page {key}")
            return found

        for _ in range(4):
            for key in popular:
                ask(key)
        for number in range(100):
            ask(f"archive {number}")
        still = [key for key in popular if ask(key)]
        print(f"{name:9} after the pass, still there: {', '.join(still) or 'nothing'}")
        print(f"{'':9} {cache.stats()}")


if __name__ == "__main__":
    main()
