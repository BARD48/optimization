# Bounded async pipeline

`concurrency.bounded_pipeline`

## Problem

A producer puts items on an `asyncio.Queue`, a few tasks work on them, somebody collects the
results. If the queue has no limit and the producer is faster than the workers, the whole input
ends up in memory. With a limit but in order, finished results can still pile up behind one slow
item. When one part fails, the others often keep running, or wait for ever on a queue that nobody
fills or empties any more.

## When to use it

- Items are read from a source (a file, a cursor, a socket), each needs some waiting, and the
  results go somewhere else.
- The input is larger than what should be in memory together.
- One failure makes the rest useless.

## Approach

Hand out a fixed number of places. The producer takes a place *before* it reads an item, and the
place is given back only when the item's result was delivered. That one limit covers the queue, the
workers and the results that wait for their turn.

## Baseline implementation

[baseline.py](baseline.py): a queue without a limit, worker tasks, `asyncio.gather` around them,
results delivered at the end.

## Optimized implementation

[optimized.py](optimized.py):

1. `asyncio.Queue(max_queued)` between producer and workers, and a semaphore with
   `workers + max_queued` places around everything.
2. Workers deliver their results themselves, one at a time under a lock. In ordered mode a result
   waits in a small table until its number is next.
3. The call watches all tasks. On the first failure, or when the caller cancels, it cancels the
   others, waits until each has finished its cleanup, closes the source and raises the failure as
   it was, not inside an exception group.

## Usage

```python
import asyncio
from velopt.concurrency import run_pipeline


async def numbers():
    for number in range(100):
        yield number


async def double(number):
    await asyncio.sleep(0)
    return number * 2


async def main():
    results = []
    stats = await run_pipeline(numbers(), double, results.append, workers=4, max_queued=8)
    assert results == [n * 2 for n in range(100)]
    print(f"{stats.items} items, never more than {stats.peak_open} between source and result")


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `source` | an async or a plain iterable; read on the event loop |
| `work` | async function for one item |
| `deliver` | plain or async function for one result, never called twice at once |
| `ordered` | results in the order of the source (default) or as they get ready |

Run the example with `velopt demo concurrency.bounded_pipeline`.

## Benchmark

```bash
velopt bench concurrency.bounded_pipeline --quick
```

A fast source yields blocks, tasks hash them after a few waits. All digests are compared. Read the
peak of queued and open items and Python's peak memory; the time is secondary.

## Time complexity

O(1) work on the loop for each item, as in the baseline, with a few more steps for the places.

## Space complexity

O(`workers` + `max_queued`) items or results. The baseline holds the whole input and all results.

## Trade-offs

- It is not faster than the endless queue. For a short list that is in memory anyway, limiting how
  many calls run at once (`gather_limited` in this package) is simpler.
- In ordered mode one slow item holds back the ones behind it once all places are used. With
  `ordered=False` it occupies only its own.
- A large `max_queued` smooths an uneven producer and costs memory; it does not add speed when the
  workers are the bottleneck.

## Limitations

- One event loop, not thread-safe. `work` must not block the loop.
- A plain iterable is read on the loop as well: a slow `next()` blocks everything.
- When several parts fail in the same turn of the loop, one failure is raised and the others are
  dropped. A `CancelledError` raised by `work` itself ends the pipeline with that error.
- Only generators are closed. A file or another iterator stays open for its owner to close.
- Results that were delivered before a failure stay delivered.

## Tests

`tests/concurrency/bounded_pipeline` compares with the endless queue under uneven work, checks the
limits on queued and open items, order, back pressure from a slow consumer, failures of each part,
cancellation once and twice, closed sources, and after every test that no task is left.
