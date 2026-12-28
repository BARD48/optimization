# Dates that become events

`caching.due_transitions`

## Problem

Caches are emptied when something is written. But some changes happen without a write: an offer
begins, a notice ends, a price for the next month comes into force. At that moment nobody tells the
caches, and they show the old state until something else happens or a short lifetime is over.

## When to use it

- Results depend on dates that are stored with the data, and invalidation is driven by writes or by
  a version number.
- Many cached results depend on the same date, or it is not known which ones do.

If a single entry knows the dates it depends on, let the entry end there: `caching.boundary_expiry`.

## Approach

Know all dates to come, wait for the next one, and make one change event out of whatever has become
due. The caches need no knowledge of dates. Remember up to which instant everything was reported, so
that a restart neither skips nor repeats anything.

## Baseline implementation

[baseline.py](baseline.py) compares all dates with the time at every tick. Relying on writes alone,
which is common too, cannot be compared: it misses the changes.

## Optimized implementation

[optimized.py](optimized.py):

1. All dates stand in a queue ordered by time. An item that gets other dates is given new entries;
   the old ones are recognised as invalid when their turn comes. If too many of them gather, the
   queue is built again.
2. `tick` takes everything that is due and calls `on_due` once, however many dates that are.
3. Only when `on_due` has returned do the dates count as done.
4. `position` is the instant up to which all is done. It is handed to `on_due`, so that it can be
   stored together with the change.

## Usage

```python
from velopt.caching import TransitionClock

now = 100.0
versions = [1]


def on_due(transitions, position):
    versions.append(versions[-1] + 1)  # and store position with it


clock = TransitionClock(on_due, clock=lambda: now)
clock.schedule("offer", [150.0, 300.0])  # begins and ends
clock.schedule("notice", [150.0, None])  # begins, has no end
assert clock.tick() == 0 and clock.next_due() == 150.0
now = 200.0
assert clock.tick() == 2 and versions == [1, 2]
assert clock.tick() == 0
```

Call `tick` from a timer, once a minute or when `next_due` is reached. With dates as objects, pass
`date.timestamp()`; a `datetime` should have a time zone.

## Benchmark

```bash
velopt bench caching.due_transitions --quick
```

Offers with two dates each are loaded, some are changed, and the clock ticks once a minute. Both
ways must report the same dates at the same ticks. `events` counts the calls of `on_due`.

## Time complexity

O(log n) to set a date, O(1) for a tick with nothing due, O(d log n) for one with d dates due, for n
dates in all. The usual way looks at n dates in every tick.

## Space complexity

O(n), including at most about as many invalid entries.

## Trade-offs

- One event for all is simple and coarse: a version that everything depends on empties everything.
  The items in `transitions` allow for something finer.
- For a few hundred dates and one tick a minute, comparing all of them costs next to nothing.
- If the dates live in a database with an index, asking it for the dates between the last position
  and now is the same idea without a copy in memory.

## Limitations

- A change is noticed at the next tick, not at the exact instant.
- **Exactly once needs your help.** Store `position` in the same transaction as the change that
  `on_due` makes. If a crash comes between two separate steps, the dates are reported again.
- With several processes, let one of them tick, or make the change depend on the stored position.
- Dates at or before `position` are not reported when they are set. The write that sets them must
  empty the caches itself, as every write does.
- After a restart, schedule all items again. The dates themselves are not stored here.
- `ValueError` for dates and positions that are not finite numbers. An exception of `on_due` is
  passed on, and the same dates are reported by the next tick, unless `on_due` has set other ones.
- Safe for threads. `on_due` runs under the lock, so other callers wait for it.

## Tests

`tests/caching/due_transitions` compares with looking at all dates while random items are set, moved
and removed, and covers restarts, several dates at once, a failing `on_due`, a clock that is set
back, calls from within `on_due`, the size of the queue, and threads.
