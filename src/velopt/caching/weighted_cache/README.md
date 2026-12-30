# Cache with a budget for its size

`caching.weighted_cache`

## Problem

"Keep the last 1000 results" is no limit on memory. If results differ in size, a thousand of them
can be a few kilobytes or many gigabytes, and one busy hour with large ones exhausts the process.

## When to use it

- Cached values differ in size by a lot: documents, images, query results, rendered pages.
- The memory the cache may use is known, and the number of values that fit is not.

## Approach

Give the cache a budget in bytes (or any other unit). Weigh each value when it is stored, and
remove the least recently used ones until the new one fits.

## Baseline implementation

[baseline.py](baseline.py) keeps the last N values in an ordered dictionary, whatever their size.

## Optimized implementation

[optimized.py](optimized.py):

1. `weigh(value)` is called once per stored value, outside the lock; the weight is kept beside it.
2. Room is made before the new value is added, so the total is never above the budget.
3. Replacing a value takes the old weight off first.
4. A value that is heavier than the whole budget is not stored: it would throw everything else out
   and then not fit. The old value of its key is removed all the same, because it is out of date.
5. `max_entries` is an optional second limit, for the case of very many tiny values.

## Usage

```python
from velopt.caching import WeightedCache

pages = WeightedCache(max_weight=50_000_000, weigh=len, max_entries=10_000)
if pages.get("report.html") is None:
    stored = pages.set("report.html", b"<html>...</html>")
    assert stored
assert pages.weight == len(pages.get("report.html"))
print(pages.stats())
```

`weigh` can be `len` for bytes, `lambda array: array.nbytes` for arrays, or any estimate that grows
with the real size.

## Benchmark

```bash
velopt bench caching.weighted_cache --quick
```

Both caches serve the same reads of small and large documents. The answers must be equal; what is
compared is the largest number of bytes held (`most_bytes_held`) and how often a document had to be
unpacked again.

## Time complexity

`get` and `pop` are O(1). `set` is O(1) amortised plus the cost of `weigh`: each stored value is
removed at most once.

## Space complexity

The sum of the weights is at most `max_weight`. Keys and the bookkeeping of each entry come on top;
`max_entries` bounds them. The baseline holds N times the largest value in the worst case.

## Trade-offs

- With a tight budget more values are computed again than with a generous count limit. The benchmark
  shows both numbers: memory is bought with work.
- For values of one size, a count limit says the same and needs no weighing.
- An exact weight of a nested object is expensive to find. A cheap estimate is usually enough, for
  example the length of the serialised form it was made from.

## Limitations

- The weight is taken once. If a stored object grows afterwards, the cache does not notice.
- The budget covers what `weigh` returns, not the memory of the process.
- `ValueError` for limits below 1 and for a negative weight. An exception from `weigh` reaches the
  caller of `set`, and the cache is unchanged.
- There is no expiry; see [ttl_cache](../ttl_cache/README.md) for values that become old.
- Thread-safe, and usable from coroutines.

## Tests

`tests/caching/weighted_cache` checks the total against a recount after thousands of random
operations, and covers values over the budget, exact fits, replacement by heavier and lighter
values, weightless values, failing weighers and many threads.
