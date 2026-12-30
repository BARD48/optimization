# Wait histogram for a pool

`measurement.wait_histogram`

## Problem

A pool that is too small does not fail. Its callers wait, and the wait is booked as "the query took
long". Nobody sees that the resource was not slow but busy. If the time to create a member is mixed
in, even a measured wait points to the wrong remedy.

## When to use it

- Threads share connections, sessions, licences or other limited things.
- You have to choose a pool size and want evidence.
- You want to wrap a lock, a semaphore or `queue.get` and see how long callers stand there.

## Approach

Record the wait of every acquisition in a small histogram, zeros included, and record the time to
create a member in another one. Waiting says "make the pool larger or hold members shorter"; slow
creation says "create them earlier".

## Baseline implementation

[baseline.py](baseline.py) is a pool made of a queue. It works, and it tells nothing.

## Optimized implementation

[optimized.py](optimized.py):

1. `WaitTimer.waiting()` wraps a blocking step. It counts who is inside now and records the time
   when the step ends, also when it ends with an exception.
2. `InstrumentedPool` waits on a condition until a member is idle or a place for a new one is free.
   Only this step is a wait.
3. A new member is created outside the lock and recorded in `creations`, so one slow creation does
   not hold up callers who could reuse another member.
4. If creation fails, its place is given back and the next caller is woken.

## Usage

```python
from velopt.measurement import InstrumentedPool, WaitTimer

pool = InstrumentedPool(create=lambda: {"session": "new"}, size=2)
with pool.member(timeout=1.0) as session:
    session["used"] = True
print("waits:", pool.waits.summary())
print("creations:", pool.creations.summary().count)

timer = WaitTimer()  # for anything else that blocks
with timer.waiting():
    pass  # for example: lock.acquire(), jobs.get()
print("longest:", timer.summary().longest)
```

`summary().in_progress` is the number of callers that wait at this moment.

## Benchmark

```bash
velopt bench measurement.wait_histogram --quick
```

More callers than members do the same work through both pools. `acquisitions_seen` and
`wait_seen_ms` are what each pool can report afterwards; the run time shows the overhead.

## Time complexity

O(log(bounds)) for each acquisition, apart from the waiting itself.

## Space complexity

O(bounds + pool size). No single wait is stored.

## Trade-offs

- Each acquisition takes two more locks for a moment. Next to a query this is nothing; next to a
  resource that is held for microseconds it is not.
- If your pool library already reports its waits, read those figures instead of adding a layer.
- A histogram answers "how many waited longer than X". For exact percentiles use
  `measurement.mergeable_histogram`.

## Limitations

- For threads, not for coroutines: waiting blocks the thread. `WaitTimer` may be used around an
  `await`, because it never blocks itself.
- Members are lent in no fair order, and are not checked, replaced or closed. It is an instrument
  and a small pool, not a connection library.
- `PoolTimeout` (a `TimeoutError`) when no member gets free in time; that wait is recorded as well.
- Exceptions inside the block pass through and the member goes back to the pool.
- `ValueError` for a size below 1 or bounds that do not increase.

## Tests

`tests/measurement/wait_histogram` holds the only member for a known time and finds that wait,
checks that slow creation is not booked as waiting, and covers timeouts, failed creation, errors in
the block, many threads, and the histogram's bounds.
