# Hot-swappable limit

`concurrency.hot_swap_limit`

## Problem

The number of jobs that may run at the same time is read once, at the start. When it turns out to
be wrong, in the middle of an incident or of a long import, changing it means a restart, and the
running work is lost or must be waited for.

## When to use it

- An operator, a schedule or a configuration service changes limits while the program runs.
- Running work must not be interrupted by that.
- Everything that uses the limit runs on one event loop.

## Approach

Compare the number of running blocks with the limit whenever something changes, instead of keeping
a count of free places. A new limit is then just another number in that comparison.

## Baseline implementation

[baseline.py](baseline.py) is a semaphore with a constant size. A new size counts after a restart.

## Optimized implementation

[optimized.py](optimized.py):

1. A task enters if fewer blocks run than the limit allows and nobody is waiting before it.
   Otherwise it waits in line.
2. `resize` sets the number and lets waiting tasks in as far as there is room now.
3. After a decrease, running blocks go on. Each one that ends lets somebody in only if the count is
   below the new limit.
4. A task that is cancelled just as it gets a place passes the place on.

## Usage

```python
import asyncio

from velopt.concurrency import SwappableLimit

limit = SwappableLimit(2)


async def job(number):
    async with limit:
        await asyncio.sleep(0.005)
        return number


async def main():
    jobs = [asyncio.create_task(job(number)) for number in range(20)]
    await asyncio.sleep(0.005)
    limit.resize(10)  # for example from an admin page
    print(sum(await asyncio.gather(*jobs)), "limit:", limit.limit)


asyncio.run(main())
```

`limit.running` and `limit.waiting` say what is going on now.

## Benchmark

```bash
velopt bench concurrency.hot_swap_limit --quick
```

Jobs run behind a limit that is raised, lowered and raised again on the way. The results are the
same. `simulated_s` shows how long all jobs take, `most_running` that the limit was followed.

## Time complexity

O(1) to enter and to leave. `resize` costs O(tasks it lets in).

## Space complexity

O(waiting tasks).

## Trade-offs

- For a limit that never changes, `asyncio.Semaphore` is enough.
- After a decrease the old load goes on until enough blocks have ended. If it must fall at once,
  the work itself has to be cancelled.
- To let the limit find its own value, see `concurrency.adaptive_limit`.

## Limitations

- It limits one process. Several processes need a common store for a common limit.
- The smallest limit is 1. To stop all work, use an `asyncio.Event` in front of it.
- `ValueError` for a limit below 1, `RuntimeError` for a `release` without `acquire`.
- For one event loop. `resize` from another thread must go through `loop.call_soon_threadsafe`.

## Tests

`tests/concurrency/hot_swap_limit` changes the limit at random under load and checks that nobody
enters above it, and covers the order, waking on an increase, draining after a decrease,
cancellation and wrong use.
