"""Three people ask for the same summary; one of them may not read everything."""

from __future__ import annotations

from collections.abc import Collection, Hashable

from velopt.caching.source_checked_hits import GuardedCache, SourceReads

READERS = {"news": {"ann", "bob", "cat"}, "salaries": {"ann", "bob"}}


def may_read(caller: str, sources: Collection[Hashable]) -> list[Hashable]:
    return [source for source in sources if caller in READERS.get(str(source), ())]


def main() -> None:
    cache: GuardedCache[str, str] = GuardedCache(may_read)

    def ask(caller: str) -> None:
        def compute(reads: SourceReads) -> str:
            print(f"  (computed for {caller})")
            return f"summary of {' and '.join(map(str, reads.readable(['news', 'salaries'])))}"

        print(f"{caller}: {cache.get('summary', caller, compute)}")

    for caller in ("ann", "bob", "cat", "cat"):
        ask(caller)
    print("bob may not read the salaries any more:")
    READERS["salaries"].discard("bob")
    try:
        ask("bob")
    finally:
        READERS["salaries"].add("bob")
    print(cache.stats())


if __name__ == "__main__":
    main()
