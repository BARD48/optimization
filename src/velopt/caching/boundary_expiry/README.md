# Boundary expiry

`caching.boundary_expiry`

## Problem

"Is the shop open?", "which price applies?", "is the offer still valid?": such answers become wrong
at an instant that is known in advance, although nobody writes anything. No invalidation comes, and
a lifetime goes on past that instant.

## When to use it

- A cached answer depends on opening hours, validity periods, embargoes, price lists or midnight.
- Those things have zones of their own, not only the server's.
- A lifetime short enough to hide the problem would make the cache useless.

## Approach

Let the computation report the boundaries it has looked at. The entry ends at the earliest one that
lies ahead, or with its lifetime if that is over sooner.

## Baseline implementation

[baseline.py](baseline.py) keeps every answer for the same time.

## Optimized implementation

[optimized.py](optimized.py):

1. `compute` receives an `Ends` and calls `ends.at(boundary)` for each instant at which its answer
   may change.
2. `expires_at` turns every boundary into UTC and takes the earliest one after the start of the
   computation, or the end of the lifetime. In UTC, because two datetimes of the same zone are
   compared by wall time, which is wrong around a change of daylight saving time.
3. An entry is served before its end, not at it. If a boundary passes while the answer is being
   computed, the answer is returned but not kept.
4. `shorten(key, boundary)` is for something that is added later, for example a new offer that
   begins tomorrow. It never prolongs an entry, and it also reaches answers being computed.

## Usage

```python
from datetime import UTC, datetime, timedelta, timezone

from velopt.caching import BoundaryCache

now = [datetime(2030, 5, 2, 15, 0, tzinfo=UTC)]  # leave out `clock` to use the real time
cache = BoundaryCache(timedelta(hours=6), clock=lambda: now[0])
closes = datetime(2030, 5, 2, 18, 0, tzinfo=timezone(timedelta(hours=2)))


def is_open(ends):
    ends.at(closes)
    return now[0] < closes


print(cache.get("shop", is_open), cache.end_of("shop"))
now[0] += timedelta(hours=1)
print(cache.get("shop", is_open))
```

With real zones, write `datetime(2030, 5, 2, 18, 0, tzinfo=ZoneInfo("Europe/Paris"))`.

| Name | Meaning |
|---|---|
| `lifetime` | longest time an answer is kept, a `timedelta` |
| `max_entries` | the entry not used for the longest time leaves first |
| `clock` | returns the present time as a datetime with a zone |
| `expires_at(now, lifetime, boundaries)` | the calculation alone, for a cache you already have |

## Benchmark

```bash
velopt bench caching.boundary_expiry --quick
```

Shops in different zones are asked during one simulated day whether they are open. A long lifetime,
a short one, and a long one with boundaries are compared. `wrong_answers` counts answers that no
longer held when they were given, `computed` how often the answer was worked out.

## Time complexity

O(1) for an entry that is found. A computation adds O(b) for its b boundaries.

## Space complexity

O(`max_entries`): one end for each answer. The boundaries themselves are not kept.

## Trade-offs

- `compute` has to know its boundaries. One that is not reported is not noticed.
- For answers without a time dependency it does the same as a plain lifetime, with a little more
  work.
- All answers that depend on midnight end at the same moment and are computed anew together. Join
  them with `caching.single_flight` if that is a burden.
- It does not notice writes. Combine it with invalidation or `caching.dependency_validation`.

## Limitations

- It relies on the wall clock. If the clock is set back, entries live longer by that much.
- `ValueError` for a boundary or clock without a time zone, a lifetime that is not above 0, or
  `max_entries` below 1.
- An exception from `compute` reaches the caller, and nothing is stored.
- Thread-safe. `compute` runs outside the lock, so two callers can compute the same answer. In
  asyncio code, `compute` must not block for long.
- An entry that has ended is removed when it is asked for, or when it is the least recently used.
- Named zones need the system's time zone data, or the `tzdata` package on Windows.

## Tests

`tests/caching/boundary_expiry` covers random schedules against the truth, a boundary exactly now,
both hours of an autumn night and the missing one in spring, boundaries that pass during a
computation, dependencies added later, threads, and the limit on entries.
