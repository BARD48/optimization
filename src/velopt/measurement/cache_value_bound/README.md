# Upper bound for a cache

`measurement.cache_value_bound`

## Problem

"Let us cache it" is decided in a meeting. Two weeks later the cache exists, with invalidation, keys
per user and an alarm, and its hit ratio is 4 %. The log of last month's requests could have told
that in a minute.

## When to use it

- A cache is proposed and there is a log of requests, or one can be written for a day.
- The size, the lifetime or the scope of a cache (for everybody, for each user) has to be chosen.
- An existing cache is suspected of costing more than it saves.

## Approach

A request can only hit if its key came before. Count such repeats for the keys, scopes, lifetimes
and sizes in question. Compare the share with the hit ratio at which the cache begins to pay.

## Baseline implementation

[baseline.py](baseline.py) builds a cache for each size, feeds it and reads its hit ratio.

## Optimized implementation

[optimized.py](optimized.py):

1. `cache_ceiling` keeps the last use of every key in order of time. The place of a key in that list
   is the number of entries a cache needs to still have it.
2. One pass therefore gives the hits for all `sizes`, and without a limit.
3. With `lifetime`, each size remembers when it stored the entry last, because a miss renews it.
4. `break_even` computes the least useful hit ratio from the costs of an answer, a lookup, a check
   and a store. `None` means that no hit ratio is enough.

## Usage

```python
from velopt.measurement import break_even, cache_ceiling

log = [("ann", "q1"), ("bob", "q1"), ("ann", "q2"), ("ann", "q1"), ("bob", "q3"), ("ann", "q2")]

shared = cache_ceiling((question for _, question in log), sizes=[1, 2])
private = cache_ceiling(log)
print(f"for everybody {shared.share():.0%}, with two entries {shared.share(2):.0%}")
print(f"for each user {private.share():.0%}")

print(f"pays from {break_even(compute=50, lookup=2, check=10):.0%} on")
print("cheap answers:", break_even(compute=3, lookup=2, store=2))
```

| Argument | Meaning |
|---|---|
| `keys` | the requests in order; put into the key whatever must not share an answer |
| `sizes` | numbers of entries to test |
| `times`, `lifetime` | moments of the requests, and how long an entry is valid |

## Benchmark

```bash
velopt bench measurement.cache_value_bound --quick
```

A log with frequent and rare keys. The hits for all sizes must equal those of real caches.

## Time complexity

O(n × (log u + s)) for n requests, u different keys and s sizes, plus moving up to u numbers in a
list for each repeat, in one block. Without sizes O(n).

## Space complexity

O(n + u), and O(u × s) with a lifetime.

## Trade-offs

- For a single size a simulated cache is just as good and as quick. One pass pays when many sizes
  are asked for.
- It is a ceiling. Entries that are invalidated early, restarts and several separate caches make the
  real hit ratio lower.
- A high ceiling is not yet a reason: cheap answers do not need a cache, however often they repeat.

## Limitations

- **A log shows the past.** A day without the weekly report misses its repeats.
- The bound by size is for caches that drop the least recently used entry and count entries, not
  bytes. Another policy can do a little better.
- Entries live `lifetime` seconds from when they were stored, not from their last use. Expired
  entries keep their place until they are pushed out.
- Keys must be equal when the answers are. Differences in spaces or order of arguments hide repeats.
- `break_even` knows average costs only. A cache can be worth it for the slowest answers alone.
- `ValueError` for impossible sizes, lifetimes and costs, for times that go backwards or are
  missing.
- Pure functions; safe for threads.

## Tests

`tests/measurement/cache_value_bound` compares with real caches on random logs, sizes and lifetimes,
checks the break-even point against the costs it is made from, and covers empty logs and wrong
arguments.
