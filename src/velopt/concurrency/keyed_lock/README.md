# Keyed lock

`concurrency.keyed_lock`

## Problem

Two updates of the same account must not overlap, so there is a lock. If it is one lock for all
accounts, every update waits for every other one. The next idea, a dictionary with a lock for each
account, never forgets a key: it grows as long as the process lives. Emptying it by hand is where
the errors begin, because someone may be waiting for the very lock that is being removed.

## When to use it

- "Read, wait, write" on things that have a key: accounts, files, sessions, cache entries.
- The number of possible keys is large or unknown.
- The first of several callers should do the work and the others should wait for it.

## Approach

A key is in the table exactly as long as its lock is held. The entry is the queue of those who
wait. Whoever finishes hands the lock directly to the first in the queue, or removes the entry if
nobody waits. There is no moment in which the lock is free while the entry still exists.

## Baseline implementation

[baseline.py](baseline.py): one `threading.Lock` or `asyncio.Lock`, with the same `hold(key)`.

## Optimized implementation

[optimized.py](optimized.py) has two classes with the same idea:

- `KeyedLock` for threads. Each waiting thread sleeps on a small lock of its own, which the holder
  releases when it hands over. A short internal lock protects the table.
- `AsyncKeyedLock` for the tasks of one event loop. Each waiting task has a future.

Giving up is the delicate part. A caller whose time runs out, or who is cancelled, may have been
handed the lock an instant before. Then it passes the lock on, and does not just walk away with it.

## Usage

```python
import asyncio
from velopt.concurrency import AsyncKeyedLock, KeyedLock

locks = KeyedLock()
with locks.hold("account 7", timeout=2.0):
    print(f"{len(locks)} key is held")


async def main():
    tasks = AsyncKeyedLock()
    async with tasks.hold("account 7"), tasks.hold("account 8"):
        print(f"{len(tasks)} keys are held")


asyncio.run(main())
```

`acquire(key)` and `release(key)` exist as well. Run the example with
`velopt demo concurrency.keyed_lock`.

## Benchmark

```bash
velopt bench concurrency.keyed_lock --quick
```

Updates with a short wait inside the lock, on keys of different popularity, by threads and by
tasks. The totals are compared: a lost update would show.

## Time complexity

O(1) to take and to release, also when a waiting caller gives up.

## Space complexity

O(keys held + callers waiting). Nothing remains of a key that nobody uses.

## Trade-offs

- The gain is the number of unrelated keys that are busy at the same time. With one hot key it is
  the global lock with more steps.
- For a very short critical section without any waiting inside, a single lock is quicker: taking a
  keyed lock means two passes through the internal lock.
- Strict order costs a switch to the next thread on each hand-over. A lock that anyone may grab
  switches less often, and lets some callers wait much longer.

## Limitations

- Not reentrant. A caller that asks for a key it already holds waits for itself; use `timeout`.
- Two keys taken in different orders by two callers can block each other, as with all locks. Sort
  the keys first.
- `TimeoutError` when `hold` gives up, `RuntimeError` when a key is released that is not held. Who
  releases is not checked.
- `KeyedLock` blocks its thread: do not use it on an event loop. `AsyncKeyedLock` belongs to one
  event loop and is not thread-safe.
- One process only.

## Tests

`tests/concurrency/keyed_lock` checks exclusion for each key under load by threads and tasks, order,
an empty table at the end, timeouts and interrupts, cancellation before and after the hand-over in
the same turn of the loop, and random cancellations.
