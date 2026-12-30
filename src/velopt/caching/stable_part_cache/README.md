# Stable part cache

`caching.stable_part_cache`

## Problem

An answer joins a costly, stable decision with a cheap list that changes often: which columns a
report has and its rows, how to present a search and what it found. Caching the whole answer shows
old rows, or must expire so soon that the costly part is done over and over.

## When to use it

- The costly part depends on things that change rarely and not on the changing list.
- Reading the list is cheap enough to do for every request.

`dependency_validation` caches the whole answer and notices changes, `source_checked_hits` checks a
cached answer against its source; this never caches the changing part at all.

## Approach

Cache the decision under its own key. Read the list, with its access check, on every request and
join the two.

## Baseline implementation

[baseline.py](baseline.py) caches the joined result for a fixed time.

## Optimized implementation

[optimized.py](optimized.py): `StablePartCache.get(key, query)` caches `decide(key)` only, runs
`fresh(query)` each time and returns `join` of the two. `parity=True` decides again on every hit
and raises `ParityError` on a difference. `allow_stale=True` permits the last list when the source
is unreachable, and marks the answer `stale`.

## Usage

```python
from velopt.caching import StablePartCache

rows = [1]
cache = StablePartCache(
    lambda report: "total", lambda report: list(rows), lambda how, data: (how, sum(data))
)
assert cache.get("r", "r").value == ("total", 1)
rows.append(2)
answer = cache.get("r", "r")
assert answer.value == ("total", 3) and answer.decision_cached
```

## Benchmark

```bash
velopt bench caching.stable_part_cache --quick
```

Simulated requests while rows are added, against caching the whole answer. The share of old
answers and the number of decisions are reported.

## Time complexity

One fresh read and one join for each request; one decision for each new key.

## Space complexity

At most `max_entries` decisions and as many last lists.

## Trade-offs

- The list is read every time: if that is the costly part, this does not help.
- A decision that secretly depends on the list is wrong until it expires; run parity tests.
- Keeping the last list for stale use costs memory also when it is never allowed.

## Limitations

- Only `unreachable` errors permit a stale list; other errors are raised and drop it.
- Include in `query` whatever access depends on, or one user's stale list reaches another.
- Thread-safe; concurrent misses may decide twice (see `single_flight`).

## Tests

`tests/caching/stable_part_cache` covers freshness, parity, expiry, invalidation during a
decision, stale use and refused access, and the bounds.
