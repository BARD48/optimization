# Fan-out with a limit

`concurrency.fan_out_limit`

## Problem

`asyncio.gather(*(call(item) for item in items))` starts all calls at once. For a few hundred items
that means a few hundred open connections, all coroutines and their arguments in memory, and a
service that answers with errors. When one call fails, `gather` raises, but the others go on in the
background: they use connections, write data, and nobody looks at their errors.

## When to use it

- The same async call for every item of a list or generator, with results wanted as a list.
- The other side, or your own memory, stands only so many calls at once.
- One failure makes the other results useless.

## Approach

Start `limit` tasks that share one iterator. Each takes the next item when it has finished the
last one. The number of tasks does not depend on the number of items, and stopping means
cancelling a handful of tasks.

## Baseline implementation

[baseline.py](baseline.py) has two usual ways: `gather` alone, and `gather` with a semaphore around
each call. The semaphore limits the calls, but still makes one task for every item at the start.

## Optimized implementation

[optimized.py](optimized.py):

1. `min(limit, len(items))` tasks take `(number, item)` pairs from one `enumerate`.
2. Each result goes to its number's place in the list, so the order is that of the input.
3. The call watches its tasks. After a failure no further item is started, the running calls are
   cancelled and waited for, and the failure is raised as itself, not in an exception group.
4. Cancellation from outside takes the same path and stays a single `CancelledError`, so
   `asyncio.timeout` around the call works.

## Usage

```python
import asyncio
from velopt.concurrency import gather_limited


async def fetch(number):
    await asyncio.sleep(0)
    return number * number


async def main():
    squares = await gather_limited(fetch, range(100), limit=10)
    assert squares[:4] == [0, 1, 4, 9]


asyncio.run(main())
```

Pass a function and the items, not finished coroutines: a coroutine is made only when it can run.
Run the example with `velopt demo concurrency.fan_out_limit`.

## Benchmark

```bash
velopt bench concurrency.fan_out_limit --quick
```

Many short calls through all three ways; the result lists are compared. `most_open` is how many
calls were open at once. Compare Python's peak memory as well.

## Time complexity

O(n) for n items, as with `gather`. There are `limit` tasks to schedule instead of n.

## Space complexity

O(n) for the results and O(`limit`) for calls and items under way. `gather` holds a task, a
coroutine and an item for every n from the start.

## Trade-offs

- When the other side has room for everything and n is small, plain `gather` finishes sooner: a
  limit is a limit.
- If every result should be kept even when some fail, catch the errors inside `work` and return
  them; `gather_limited` treats each failure as the end.
- Several fan-outs at the same time each have their own limit. For one limit over all of them, share
  a semaphore.

## Limitations

- One event loop, not thread-safe. The iterator is read on the loop, so its `next()` must be quick.
- When several calls fail in the same turn of the loop, one failure is raised and the others are
  dropped. A call that raises `CancelledError` itself ends the whole with that error.
- Cancelling waits for the calls' own cleanup. A call that swallows its cancellation and goes on
  holds up the end.
- `limit` below 1 is a `ValueError`.

## Tests

`tests/concurrency/fan_out_limit` compares results and order with `gather` for many sizes and
limits, counts open calls, checks that the input is read lazily, that a failure starts nothing new,
that cancellation (once and twice) waits for every cleanup, and that no task is left.
