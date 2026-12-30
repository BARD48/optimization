# Read ahead with a small window, in order

`io.windowed_fetch`

## Problem

Many objects are read from a store that takes a moment for each: object storage, an HTTP service,
a database over the network. Reading them one by one spends the time on waiting. Starting all
reads at once fills the memory and floods the store.

## When to use it

- Objects are processed in a fixed order, for example the parts of a file or the pages of a book.
- The store answers several requests at the same time, and waiting for it dominates.

## Approach

Keep a few reads running ahead of the consumer. Hand the results out in the order of the keys,
and start the next read only when the consumer has moved on.

## Baseline implementation

[baseline.py](baseline.py) reads an object, yields it, and reads the next.

## Optimized implementation

[optimized.py](optimized.py), `fetch_ordered`, an async generator:

1. Starts reads until `window` are open, and waits for the **oldest**.
2. Yields it as an `Item`. No new read starts while the consumer works on it, so the number of
   objects in memory is limited by the window, however slow the consumer is.
3. An object the store does not have becomes an item with `missing=True`, in its place.
4. Any other error is raised when its turn comes. What was before it has been delivered.
5. On an error, a cancellation or an early end, the open reads are cancelled and waited for.

## Usage

```python
import asyncio
from contextlib import aclosing

from velopt.io import fetch_ordered

store = {"a": b"first", "c": b"third"}


async def read(key):
    await asyncio.sleep(0.001)
    return store[key]


async def main():
    async with aclosing(fetch_ordered("abc", read, window=2)) as items:
        async for item in items:
            print(item.key, "missing" if item.missing else item.value)


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `keys` | any iterable; it is read only as far as needed |
| `fetch` | async function that returns the object for a key |
| `window` | most objects being read, waiting or being worked on |
| `missing` | exceptions that mean "not there"; `KeyError` and `FileNotFoundError` by default |

## Benchmark

```bash
velopt bench io.windowed_fetch --quick
```

A store with a simulated delay. Keys, contents and missing ones must be equal and in the same
order; the largest number of objects held at a time is reported.

## Time complexity

The same number of reads. The waiting shrinks up to `window` times, if the store keeps up.

## Space complexity

At most `window` objects, one more while a consumer that still keeps the last item waits for the
next. The baseline holds one.

## Trade-offs

- If working on an object takes longer than reading it, only one read ahead helps; a larger window
  just holds more memory.
- A store with a limit on requests is reached sooner. Choose the window by that limit.
- One slow object at the front holds back the finished ones behind it. If order does not matter,
  take them as they complete.

## Limitations

- Reads that have started ahead of an error or an early stop were in vain.
- `fetch` must react to cancellation; otherwise closing waits for it.
- A `KeyError` from a mistake inside `fetch` looks like a missing object. Name the store's own
  exception in `missing=`.
- Without `aclosing`, breaking out of the loop leaves the open reads running until the generator
  is collected.
- `ValueError` for a window below 1, when the first item is asked for. No retries and no timeouts:
  put them into `fetch`. For one event loop; one consumer.

## Tests

`tests/io/windowed_fetch` finishes reads in every order with a store that is driven by hand, counts
open reads and objects held, and covers missing objects, errors in and out of turn, early stops,
cancellation and lazy keys.
