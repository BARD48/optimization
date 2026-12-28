# Eviction by cost

`caching.cost_aware_eviction`

## Problem

One cached value took seconds to make and another one a millisecond. A cache that drops the least
recently used value treats them alike: a few cheap values push out an expensive one, and somebody
waits seconds for it again.

## When to use it

- The costs of the values differ by a factor of ten or more, and the cost of each is known when it
  is stored: the measured time, a price, a number of rows.
- Not everything fits.

## Approach

Give each entry a priority: how often it was used, times its cost, divided by its size. Drop the
lowest one. So that a value does not live on its past for ever, a clock is added to the priority: it
stands at the priority of the last entry that was dropped, and only a new use brings an entry up to
the present clock.

## Baseline implementation

[baseline.py](baseline.py) has the same limit for the total size and drops the least recently used
value.

## Optimized implementation

[optimized.py](optimized.py):

1. A use computes the priority of the entry anew and puts it on a heap. Older items of the same
   entry on the heap are recognised by a serial number and skipped.
2. To make room, the lowest valid item is taken from the heap, its entry is dropped, and the clock
   is set to its priority.
3. Equal priorities are ordered by the last use, so with equal costs and sizes the cache behaves
   much like one that also counts uses.
4. When more than half of the heap is out of date, it is built again.

## Usage

```python
from velopt.caching import CostCache

cache = CostCache(max_size=2)
cache.set("report", "expensive", cost=5.0)
cache.set("page", "cheap", cost=0.01)
cache.set("other page", "cheap", cost=0.01)
assert "report" in cache and "page" not in cache
assert cache.get("report") == "expensive"
```

| Argument | Meaning |
|---|---|
| `max_size` | limit for the sum of all sizes |
| `cost` | what it took to make the value: any number from 0 on, the same unit for all |
| `size` | what the value takes: any number above 0; default 1, which limits the number of values |

## Benchmark

```bash
velopt bench caching.cost_aware_eviction --quick
```

Reports of very different cost are asked for, and both caches have the same room. All answers must
be right. `cost_of_misses` is what had to be spent again; the number of misses alone does not show
it.

## Time complexity

O(log n) for a use and for storing, against O(1). Building the heap again is O(n) once in about n
uses.

## Space complexity

O(n): the entries, and up to about twice as many items on the heap.

## Trade-offs

- If all values cost about the same, it only adds work to each use.
- It may have more misses than the usual way, and still less to do: many cheap ones instead of a few
  expensive ones.
- An expensive value that nobody asks for stays longer than it would otherwise. How long depends on
  what is stored meanwhile; the clock sees to it that it goes in the end.
- The rule cares about the total cost. If single long waits are the problem, keep those values
  ready by other means.

## Limitations

- The result is as good as the costs that are passed in. If a value was slow because the machine was
  busy, it counts as expensive.
- Entries have no maximum age.
- Use whole numbers for sizes. Sums of fractions are rounded, and the limit with them.
- `set` returns `False` for a value larger than the whole cache and stores nothing.
- `ValueError` for a negative cost, a size of 0 or less, and numbers that are not finite.
  Thread-safe.

## Tests

`tests/caching/cost_aware_eviction` compares each eviction with a slow model that looks at all
entries, and covers the limit, ties, the clock, replaced values, the size of the heap, refused
numbers and threads.
