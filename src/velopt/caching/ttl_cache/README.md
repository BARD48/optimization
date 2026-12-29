# Cache with a size and an age limit

`caching.ttl_cache`

## Problem

A dictionary used as a cache grows for as long as the process lives. Adding an expiry time to each
value does not help much: an entry is only looked at when its key is asked for again, so keys that
never come back stay in memory for ever.

## When to use it

- A long-running process caches values whose keys come from outside: users, queries, addresses.
- Values may be reused for a known time and must not be served after it.
- Entries are of similar size. If they differ a lot, bound the bytes instead: see
  [weighted_cache](../weighted_cache/README.md).

## Approach

Bound both things: the number of entries and their age. Make room by removing what is already
useless (expired), and only then the entry that was not used for the longest time.

## Baseline implementation

[baseline.py](baseline.py) keeps `(value, deadline)` in a dictionary. It never returns an expired
value, but it removes one only when the same key is read again.

## Optimized implementation

[optimized.py](optimized.py):

1. An ordered dictionary holds the entries, the least recently used one first.
2. A heap holds the deadlines, so expired entries are found without a walk through the cache, even
   when single entries have lifetimes of their own.
3. A replaced or removed entry leaves a stale item in the heap. Each item carries a number that is
   compared with the entry's, and the heap is rebuilt when stale items outnumber live ones.
4. One lock guards every method. The clock is monotonic, so a change of the system time neither
   revives nor kills entries, and it can be replaced in tests.

## Usage

```python
from velopt.caching import TTLCache

cache = TTLCache(max_entries=1000, ttl=60)
cache.set("user:7", {"name": "Ada"})
cache.set("user:8", None, ttl=5)  # None is a value; this entry lives shorter

missing = object()
assert cache.get("user:7") == {"name": "Ada"}
assert cache.get("user:8", missing) is None
assert cache.get("user:9", missing) is missing
print(cache.stats())
```

## Benchmark

```bash
velopt bench caching.ttl_cache --quick
```

Both caches answer the same stream of lookups. The answers must be equal; what is compared is the
largest number of entries held (`most_entries`) and how often a value had to be computed.

## Time complexity

`get` and `pop` are O(1). `set` is O(log n) amortised, for the heap. The baseline is O(1) for both.

## Space complexity

O(`max_entries`): the entries and at most about twice as many heap items. The baseline is
O(number of different keys ever seen).

## Trade-offs

- Every operation costs more than a dictionary's: a lock, the order of use, the heap. If all
  possible keys fit in memory and never expire, a dictionary is the better cache.
- A bound that is too small turns the cache into pure overhead. Watch `evicted` in `stats()`.
- `functools.lru_cache` is faster when there is no lifetime and the values come from one function.
- Entries may have lifetimes of their own (`ttl=`). For figures over a period, the lifetime can grow
  with the length of the period: a long one changes less in relative terms and costs more to compute.

## Limitations

- Values are returned as they are, not copied. Do not change a cached object in place.
- Two callers that miss the same key at the same time both compute it. Combine with
  [single_flight](../single_flight/README.md) when that is expensive.
- An expired entry may stay in memory until the cache is full, its key is read, or `len()` or
  `stats()` is called; it is never returned.
- `ValueError` for `max_entries` below 1 or a lifetime that is not above 0. Keys must be hashable.
- Thread-safe. Usable from coroutines, because no method waits for anything but a short lock.

## Tests

`tests/caching/ttl_cache` compares the cache with a simple model on random operations, and covers
expiry at the exact deadline, the order of eviction, `None` as a value, lifetimes per entry, a
bounded heap, wrong arguments, finalisers that use the cache, and many threads.
