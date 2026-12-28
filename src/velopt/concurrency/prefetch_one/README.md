# Prefetch one

`concurrency.prefetch_one`

## Problem

A loop asks for an item, waits for it, uses it, and asks for the next. Preparing and using take
turns, although they could overlap. The other extreme prepares everything before the loop starts:
the first item comes late, all of them are in memory, and what is prepared after the loop stops is
wasted.

## When to use it

- Preparing an item waits for something else than using it does: load a page while the one before
  is processed, render the next part while this one is sent.
- Items are large, or the consumer often stops early.
- The order matters.

## Approach

Keep exactly one item in preparation. That is enough to overlap the two halves of the loop, and
the least that can be wasted.

## Baseline implementation

[baseline.py](baseline.py) has both usual ways: plain iteration, and a list of everything.

## Optimized implementation

[optimized.py](optimized.py):

1. On entering the block a task asks the source for its first item.
2. `__anext__` waits for that task, starts the next one, and returns the item. The source is asked
   again only when its last answer has been taken, so it never runs twice at a time.
3. The end of the source and its errors arrive in their place in the order.
4. On leaving the block the running preparation is cancelled and waited for, and the source is
   closed. `discarded` says whether an item was begun for nothing.

## Usage

```python
import asyncio

from velopt.concurrency import prefetch


async def pages():
    for number in range(5):
        await asyncio.sleep(0.005)  # load
        yield f"page {number}"


async def main():
    async with prefetch(pages()) as items:
        async for page in items:
            print(page)
            await asyncio.sleep(0.005)  # use
            if page == "page 3":
                break
    print("prepared for nothing:", items.discarded)


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.prefetch_one --quick
```

Pages with random loading and reading times, in simulated time, for a reader that stops after two
thirds. All ways read the same pages. Compare the waiting, the pages loaded, and how many were in
memory at once.

## Time complexity

For each item the longer of preparing and using, instead of their sum.

## Space complexity

O(1): the item in use and one more.

## Trade-offs

- If preparing takes much longer than using, one item ahead helps little. Prepare several at a
  time with a bounded pipeline instead.
- If both halves compute in Python on the event loop, they cannot overlap and nothing is gained.
  Blocking work belongs in `asyncio.to_thread` inside the source.
- One item may be prepared for nothing when the loop stops early.

## Limitations

- Use it inside `async with`; iteration outside of the block raises `RuntimeError`.
- The item ahead is prepared before the current one has been used. If the use decides what comes
  next, for example by a cursor, do not prefetch.
- An error in an item that nobody asked for is dropped when the block ends.
- If waiting for an item is cancelled, for example by a timeout, the preparation goes on, and the
  next request gets the item.
- Several consumers may share the iterator; each item goes to one of them.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/prefetch_one` covers the order, that only one item is in preparation, errors
and the end of the source, early stops, cancellation while waiting and while closing, and the
count of discarded items.
