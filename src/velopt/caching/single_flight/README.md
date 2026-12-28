# One computation for identical concurrent calls

`caching.single_flight`

## Problem

A cache does not help while the value is still being computed. If a popular entry is missing or
has just expired, every caller that arrives before it is ready misses too, and starts the same
query. The load is highest exactly when the system is busiest.

## When to use it

- The same expensive result is asked for by several callers at once.
- The result is the same for all of them, including permissions and settings; see
  [scoped_keys](../scoped_keys/README.md).
- The work may be shared: it reads, or is safe to do once for several callers.

## Approach

Remember which keys are being computed. The first caller of a key starts the work, the others wait
for it, and all get the same result or the same exception. Then forget the key.

## Baseline implementation

[baseline.py](baseline.py): every caller runs the computation itself.

## Optimized implementation

[optimized.py](optimized.py), `SingleFlight` for coroutines:

1. The work runs in a task of its own, not inside the first caller. Callers wait for the task
   without owning it, so one that is cancelled leaves and the others still get their result.
2. Callers are counted. When the last one leaves, the key is removed and then the task is
   cancelled, in this order: a caller that arrives during the cancellation starts fresh work and
   does not join a task that is ending.
3. The key is removed before the waiting callers wake up, so a caller that got an exception and
   tries again at once really runs the work again.
4. When `max_flights` keys are in the air, further ones are computed directly by their callers.

`ThreadSingleFlight` does the same for threads. The first caller computes in its own thread.
Followers can give up with a `timeout`. If the computing thread is interrupted
(`KeyboardInterrupt`, `SystemExit`), one of the followers takes over.

## Usage

```python
import asyncio
from velopt.caching import SingleFlight

flights = SingleFlight()


async def load_report(day):
    async def query():
        await asyncio.sleep(0.01)  # the expensive part
        return {"day": day, "total": 42}

    return await flights.do(("report", day), query)


async def main():
    return await asyncio.gather(*(load_report("monday") for _ in range(20)))


reports = asyncio.run(main())
assert len(reports) == 20 and reports[0]["total"] == 42
```

With threads: `ThreadSingleFlight().do(key, compute, timeout=5)`.

## Benchmark

```bash
velopt bench caching.single_flight --quick
```

Many callers ask few questions at the same moment, in front of an empty cache. Answers must be
equal; time and the number of computations (`computed`) are compared.

## Time complexity

For k different keys and n callers: k computations and O(n) bookkeeping, instead of n
computations.

## Space complexity

O(k) entries while they are computed, at most `max_flights`; nothing afterwards.

## Trade-offs

- Callers that seldom overlap gain nothing and pay for a task and a dictionary entry per call.
- All callers share one fate: if the one computation is slow or fails, it is slow or fails for
  all.
- It removes simultaneous work only. For repeated work, keep the result in a cache: look there
  first, then call `do`, and store the result inside the computation.

## Limitations

- Every caller gets the **same object**. Do not change it in place.
- The computation sees the context variables, and so the logging or tracing context, of the caller
  that came first.
- An exception reaches all callers as one shared object. It is not remembered.
- A computation that calls `do` with its own key waits for itself for ever.
- `SingleFlight` belongs to one event loop and is not thread-safe; `ThreadSingleFlight` is
  thread-safe and blocks, so do not call it from a coroutine.
- A caller that leaves last does not wait for the cancelled work to finish its clean-up.
- One process only: two processes still do the work twice.

## Tests

`tests/caching/single_flight` covers sharing, shared errors and a fresh run after them,
cancellation of the first, of one and of all callers, arrivals during a cancellation, the limit,
eager tasks, and for threads barriers, timeouts and an interrupted leader. No task is left behind.
