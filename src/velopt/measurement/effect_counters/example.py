"""A search over an index that was never filled is very fast."""

from __future__ import annotations

from functools import partial

from velopt.measurement.effect_counters import WorkCounter, WorkMissing, baseline, require_work


def search(index: dict[str, list[int]], queries: list[str], counter: WorkCounter) -> int:
    hits = 0
    for query in queries:
        rows = index.get(query, [])
        counter.add("queries")
        counter.add("rows", len(rows))
        hits += sum(row % 7 == 0 for row in rows)
    return hits


def main() -> None:
    queries = [f"word{n}" for n in range(200)]
    full = {query: list(range(500)) for query in queries}
    for title, index in (("filled index", full), ("index that failed to load", {})):
        counter = WorkCounter()
        try:
            with require_work(counter, queries=200, rows=(10_000, None)):
                _, seconds = baseline.timed(partial(search, index, queries, counter))
            print(f"{title}: {seconds * 1000:.2f} ms, valid, {counter.counts()}")
        except WorkMissing as error:
            print(f"{title}: {seconds * 1000:.2f} ms, but invalid: {error}")


if __name__ == "__main__":
    main()
