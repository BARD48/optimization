"""A source that returns nothing at its first attempt, and links that stop working."""

from __future__ import annotations

from collections.abc import Callable

from velopt.caching.validated_entries import ValidatedCache
from velopt.caching.validated_entries.baseline import TrustingCache


def _flaky() -> Callable[[], str]:
    answers = iter(["", "forty-two"])
    return lambda: next(answers)


def main() -> None:
    trusting: TrustingCache[str, str] = TrustingCache()
    checked: ValidatedCache[str, str] = ValidatedCache(useful=lambda text: len(text) > 3)
    print("the source answers with nothing once, then it works")
    for name, cache in (("store anything", trusting), ("ValidatedCache", checked)):
        source = _flaky()
        print(f"{name}: {[cache.get_or_compute('question', source) for _ in range(3)]}")

    alive = {"link-1", "link-2"}
    links: ValidatedCache[str, str] = ValidatedCache(useful=bool, valid=alive.__contains__)
    links.get_or_compute("file", lambda: "link-1")
    alive.discard("link-1")
    print(f"after link-1 has expired: {links.get_or_compute('file', lambda: 'link-2')}")
    print(f"counters: {links.stats()}")


if __name__ == "__main__":
    main()
