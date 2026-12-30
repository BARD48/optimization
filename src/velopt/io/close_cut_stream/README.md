# Close a stream when its reader leaves

`io.close_cut_stream`

## Problem

A reader leaves an async stream early: it has found what it wanted, an error occurred, or the
client went away. The generator behind the stream stays suspended where it was. Its connection,
its lock and its running query are released some time later, or never while a variable still
refers to it.

## When to use it

- Async generators hold something: a database cursor, an HTTP response, a task, a semaphore.
- Their readers do not always read to the end.

## Approach

Bind the life of the stream to a block. Whatever ends the block also closes the stream, before the
next line runs.

## Baseline implementation

[baseline.py](baseline.py) is a bare `async for` with a `break`.

## Optimized implementation

[optimized.py](optimized.py), `closing_stream`, an async context manager:

1. Gives out the stream itself, so the loop costs nothing extra.
2. Calls `aclose()` at the end of the block, after `break`, `return`, an exception and a
   cancellation. In the generator this raises `GeneratorExit` at its `yield`, and its `finally`
   runs to the end.
3. Closes the sources named after the stream as well. A chain such as `parse(read())` needs
   this: closing `parse` does not close `read`.
4. Closes all of them even if one fails, and then raises the first error.

For a single generator the standard `contextlib.aclosing` does the same and is just as good. This
one adds chains, and accepts streams that have no `aclose`.

## Usage

```python
import asyncio

from velopt.io import closing_stream


async def read():
    try:
        for number in range(1000):
            yield number
    finally:
        print("read: closed")


async def doubled(source):
    try:
        async for number in source:
            yield number * 2
    finally:
        print("doubled: closed")


async def main():
    source = read()
    async with closing_stream(doubled(source), source) as stream:
        async for number in stream:
            if number > 3:
                break
    print("left with", number)


asyncio.run(main())
```

## Benchmark

```bash
velopt bench io.close_cut_stream --quick
```

The first items of many streams are read. The items must be equal; the largest number of
producers alive at the same time is reported.

## Time complexity

One `aclose()` per stream. The baseline does the same work later, in a task of its own for each
stream.

## Space complexity

O(1). Without closing, all streams that were left and not yet collected are held.

## Trade-offs

- The reader waits while the stream closes. If that takes long, for example because a transaction
  is rolled back, it is felt here and not in the background.
- For a stream that is always read to its end there is nothing to close.

## Limitations

- **Close from the task that reads.** While another task waits for an item of the same generator,
  `aclose()` raises `RuntimeError`. Cancel and await that task first.
- A generator that ignores `GeneratorExit` and yields again raises `RuntimeError` when closed.
- A `finally` in the stream that hangs also hangs the reader; put a timeout into it.
- An error while closing replaces an error of the block, which is kept as its context.
- For one event loop.

## Tests

`tests/io/close_cut_stream` checks, with the garbage collector switched off and a reference held,
that `finally` has run right after the block for every way to leave it, and covers chains, their
order, failing and cancelled closing, and streams that cannot be closed.
