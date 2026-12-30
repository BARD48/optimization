# Byte-bounded queue

`concurrency.byte_bounded_queue`

## Problem

A queue between a fast producer and a slow consumer is bounded by a number of items. That works
as long as the items are alike. When a few of them are a thousand times larger than the others,
the same number of items can fill the memory.

## When to use it

- Items differ widely in size: files, pages, images, messages, batches of rows.
- The producer can be faster than the consumer.
- The memory for what is under way must stay within a known bound.

## Approach

Count what matters. The queue is full when the next item would bring it over a number of bytes, or
over a number of items.

## Baseline implementation

[baseline.py](baseline.py) is `asyncio.Queue` with `maxsize`.

## Optimized implementation

[optimized.py](optimized.py):

1. Asks `size(item)` once, in `put`, and keeps the number next to the item.
2. Lets the item in if both limits allow it, or if the queue is empty. So an item above the limit
   passes alone instead of waiting for ever.
3. Makes other producers wait in line. Room is given strictly in order, so small items cannot keep
   a large one out.
4. Reserves the room when it wakes a producer. If that one is cancelled at the same moment, the
   room goes to the next.

## Usage

```python
import asyncio

from velopt.concurrency import ByteQueue


async def main():
    queue = ByteQueue(max_items=100, max_bytes=1_000_000)

    async def produce():
        for size in (10, 900_000, 2_000_000, 30):
            await queue.put(bytes(size))
        await queue.put(b"")  # the end

    producer = asyncio.create_task(produce())
    while data := await queue.get():
        print(len(data), "bytes")
    await producer


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `max_items` | at most so many items |
| `max_bytes` | at most so many bytes, except for a single item that is larger |
| `size` | function that returns an item's bytes; default `len` |

## Benchmark

```bash
velopt bench concurrency.byte_bounded_queue --quick
```

Mostly small files and a few large ones, from a fast reader to a slow writer. The checksums must be
equal. Compare the most bytes in the queue and the Python peak.

## Time complexity

O(1) for each `put` and `get`. A cancelled `put` looks through the waiting producers.

## Space complexity

`max_bytes`, or one item if that is larger, plus the item each waiting producer holds in its hand.

## Trade-offs

- For items of about the same size a count is enough, and `asyncio.Queue` is quicker.
- A large item at the head of the line keeps small ones behind it waiting, although they would fit.
  That is the price of the order.
- A lower bound means more switches between producer and consumer.

## Limitations

- The bound is on the queue. Each producer that waits still holds its own item, and so does the
  consumer.
- `size` is trusted. For text `len` counts characters and not bytes; for objects give a function
  that estimates.
- A change of an item after `put` is not noticed.
- There is no end marker and no `join`. Send a value of your own to say "finished".
- `ValueError` for limits below 1 or a negative size.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/byte_bounded_queue` checks random traffic with several producers and consumers
against both limits, the order, items above the limit, and cancellation of both sides without a
lost or doubled item.
