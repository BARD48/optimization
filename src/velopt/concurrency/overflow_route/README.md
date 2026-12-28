# Overflow route

`concurrency.overflow_route`

## Problem

There are two ways to a result: a better one with little capacity, and another that costs more or
takes longer but always has room. If the second is only used after an error, everybody stands in
line for the first in busy hours and waits longer than the second would have taken. When the first
is broken, every call finds that out for itself.

## When to use it

- Two paths give equivalent results: a local and a remote model, a cache and its source, a replica
  and the primary, a graphics card and the processor.
- The preferred one has a fixed number of places.
- The alternative can take what does not fit.

## Approach

Let a few calls wait for the preferred path and send the rest elsewhere at once. Remember that a
path is broken instead of asking it again with every call.

## Baseline implementation

[baseline.py](baseline.py) puts a semaphore in front of the preferred path and uses the alternative
after a failure.

## Optimized implementation

[optimized.py](optimized.py):

1. `running` calls use the preferred path, `waiting` more stand in line, in order. Every further
   call takes the alternative without waiting.
2. If the preferred path fails, the same call goes on with the alternative, so callers see no
   error.
3. After `failures` failures in a row the path rests for `rest` seconds. The line is sent to the
   alternative at once.
4. After the rest a single call tries it. If it works, the path is open again; if not, it rests
   again. Calls that were started before the rest no longer decide anything.
5. `counts` says how many calls went where.

## Usage

```python
import asyncio

from velopt.concurrency import OverflowRoute


async def local_model(text):
    await asyncio.sleep(0.002)
    return len(text)


async def remote_model(text):
    await asyncio.sleep(0.005)
    return len(text)


async def main():
    route = OverflowRoute(local_model, remote_model, running=2, waiting=2, failures=3, rest=30)
    print(await asyncio.gather(*(route("x" * n) for n in range(10))))
    print(route.counts)


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `running` | places on the preferred path |
| `waiting` | how many calls may wait for one; default 0 |
| `failures` | failures in a row that start a rest; default 3 |
| `rest` | seconds; default 30 |
| `errors` | exceptions that count as a failure of the path; default all |
| `clock` | for tests |

A good value for `waiting` keeps the line shorter than the time the alternative takes longer:
places × (alternative − preferred) / preferred.

## Benchmark

```bash
velopt bench concurrency.overflow_route --quick
```

More calls arrive than the preferred path can do, and it breaks down for a third of the time. All
answers are the same. Compare the longest call and the failed calls.

## Time complexity

O(1) for each call.

## Space complexity

O(`waiting`).

## Trade-offs

- More calls use the alternative. If it costs money, `waiting` is the knob between delay and cost.
- While the load fits into `running`, both ways do the same.
- With only the error handling in mind, a circuit breaker without places is simpler.

## Limitations

- **The results must be equivalent.** Nothing here compares them.
- A path that hangs is not a path that fails. Put a timeout inside `preferred`; a `TimeoutError`
  then counts as a failure.
- A failed call runs twice, once on each path. Its effects must allow that.
- An error of the alternative is raised. An error that is not in `errors` is raised without
  trying the alternative.
- A cancelled call frees its place or leaves the line and counts neither as success nor as
  failure. If it was the one that tries the path after a rest, the next call takes that part.
- `ValueError` for numbers that make no sense.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/overflow_route` covers the places, the bounded line and its order, failures and
the rest, the single trial afterwards, late results of older calls, and cancellation in every
state.
