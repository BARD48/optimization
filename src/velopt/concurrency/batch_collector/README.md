# Batch collector

`concurrency.batch_collector`

## Problem

Each request looks up one thing. A hundred requests at the same time make a hundred calls to a
database or a service that could have answered all of them in one. Every call pays for its own
round trip and holds a connection.

## When to use it

- The other side has a batch form: `WHERE id = ANY(...)`, a bulk endpoint, a model that takes a
  list.
- Single requests arrive close together, from callers that know nothing of each other.
- A few milliseconds more for a request do not matter.

## Approach

Let the first request wait for a moment. What arrives in that time travels with it, and each
caller gets its own result back.

## Baseline implementation

[baseline.py](baseline.py) calls the batch function with a single item each time.

## Optimized implementation

[optimized.py](optimized.py):

1. `get(item)` adds the item and a future to the open batch. The first item starts a timer.
2. The batch is sent when the timer ends or when it has `max_items`, whichever comes first.
3. The results are handed out by position. A result that is an exception is raised to the one
   caller it belongs to.
4. If the call fails, returns a wrong number of results or is cancelled, every caller of the batch
   gets an error. Nobody waits for ever.
5. A cancelled caller takes its item out of a batch that has not been sent, and does not disturb
   one that has.

## Usage

```python
import asyncio

from velopt.concurrency import BatchCollector


async def fetch_names(ids):
    print("one query for", ids)
    return [f"name {number}" if number else KeyError(number) for number in ids]


async def main():
    async with BatchCollector(fetch_names, max_items=100, window=0.005) as names:
        print(await asyncio.gather(*(names.get(number) for number in (3, 1, 2))))


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `call` | async function: a list of items in, a sequence of results in the same order out |
| `max_items` | a batch with so many items is sent at once; default 100 |
| `window` | seconds the first item waits for others; default 0.005 |

## Benchmark

```bash
velopt bench concurrency.batch_collector --quick
```

Lookups at random moments against a simulated store with a fixed cost for each call and four
connections. The values must be equal. Compare `calls` and `simulated_s`.

## Time complexity

O(1) for each item. Calls: one for each batch instead of one for each item.

## Space complexity

O(items that wait or are being fetched).

## Trade-offs

- Every item may wait up to `window` longer. With few requests that is all it does.
- One slow item makes its whole batch slow.
- If a caller already has a list, call the batch function directly.
- `window=0` collects only what is asked for in the same turn of the event loop. That is often
  enough after a `gather`, and costs almost no delay.

## Limitations

- Equal items are not merged: they appear twice in the batch.
- If the call fails, all callers get the same exception object. Nothing is repeated.
- The number of batches at the same time is not limited. Put a semaphore into `call` if it must
  be.
- A call goes on when all of its callers have been cancelled.
- `get` after closing raises `RuntimeError`. If `aclose` is cancelled, running calls are cancelled
  and their callers get a `RuntimeError`.
- `ValueError` if `max_items` is below 1 or `window` is negative.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/batch_collector` covers the window and the size limit, results in order, single
and common failures, wrong result counts, cancelled callers before and after sending, closing and
a cancelled close.
