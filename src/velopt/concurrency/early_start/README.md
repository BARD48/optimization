# Early start

`concurrency.early_start`

## Problem

A function awaits its inputs one after another, in the order in which it uses them. Most of them
do not depend on each other, but the waiting times add up. Starting them all by hand leads to
other trouble: tasks that go on after an error, and errors that nobody sees.

## When to use it

- One piece of work needs several slow inputs: queries, requests, files.
- Some of them need others first, so a single `gather` does not fit.
- Some are nice to have, and the work can go on without them.

## Approach

Start each input at the line where everything it needs is known, and await it at the line where it
is used. A scope makes sure that nothing outlives the work.

## Baseline implementation

[baseline.py](baseline.py) offers the same methods, but an input runs when it is awaited.

## Optimized implementation

[optimized.py](optimized.py):

1. `early.start(coroutine)` makes a task at once and returns it.
2. `early.optional(coroutine, default)` returns a future that gives the default if the input
   fails. Only this input is lost; its error is kept in `early.dropped`.
3. When the block ends, by its last line, an error or a cancellation, the inputs that are still
   running are cancelled once and waited for. Errors that nobody awaited are looked at, so the
   loop does not log them.

## Usage

```python
import asyncio

from velopt.concurrency import start_early


async def load(what):
    await asyncio.sleep(0.005)
    return what


async def main():
    async with start_early() as early:
        user = early.start(load("user"))
        news = early.start(load("news"))
        advert = early.optional(load("advert"), default=None)
        orders = early.start(load(f"orders of {await user}"))  # as soon as the user is known
        print(await user, await news, await advert, await orders)


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.early_start --quick
```

Pages are built from five inputs, one of which needs another and one of which sometimes fails. The
pages are the same. `simulated_s` is the time spent waiting.

## Time complexity

The wait is the longest chain of inputs that need each other, instead of the sum of all.

## Space complexity

O(inputs): one task each.

## Trade-offs

- An input that turns out not to be needed was started for nothing.
- All inputs hit the other side at the same time. If they share one connection or a small pool,
  they wait there instead.
- For work done by the processor nothing is gained: tasks share one thread.
- If all inputs are known at the start and all are needed, `asyncio.TaskGroup` or `gather` is
  enough. For a larger graph see `concurrency.dependency_graph`.

## Limitations

- An error of a required input appears where it is awaited, not earlier. The lines before that
  still run.
- A required input that nobody awaits is dropped, with its error, when the block ends.
- An input that ignores its cancellation holds up the end of the block.
- `start` after the block raises `RuntimeError` and closes the coroutine.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/early_start` covers the time and order of starts, required and optional
failures, leaving the block early, by an error and by a cancellation, and that no task and no
error is left.
