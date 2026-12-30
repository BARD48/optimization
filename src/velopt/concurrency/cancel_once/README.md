# Cancel once

`concurrency.cancel_once`

## Problem

`Task.cancel()` only asks. A task that is writing its state in a `finally` block needs time to end,
and code that keeps calling `cancel()` until the task is gone interrupts exactly that block. The
task disappears, but its connection stays open or its file is half written.

## When to use it

- A service stops background tasks that close, flush or give something back.
- You must know whether a task has really ended before you go on.
- The code that stops the task can itself be cancelled, for example by a timeout around the
  shutdown.

## Approach

Ask once, then wait. Only a task that did not react within its time is asked again, and one that
ignores every request is reported instead of waited for without end.

## Baseline implementation

[baseline.py](baseline.py) cancels every few milliseconds until the task is done.

## Optimized implementation

[optimized.py](optimized.py):

1. Cancels once, unless somebody else already did, and waits up to `grace` seconds with
   `asyncio.wait`, which neither cancels the task nor raises its error.
2. Repeats that at most `rounds` times.
3. Holds a cancellation of the caller back until the task has ended, then raises it.
4. Returns `Stopped(ended, cancels, error)`. The task's error is read, so the loop has nothing to
   report as "never retrieved", also when a task that was given up on fails later.

## Usage

```python
import asyncio

from velopt.concurrency import stop_task


async def worker():
    try:
        await asyncio.Event().wait()
    finally:
        await asyncio.sleep(0.01)  # save something


async def main():
    task = asyncio.create_task(worker())
    await asyncio.sleep(0)
    result = await stop_task(task, grace=2.0)
    print(result.ended, result.cancels, result.error)


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `grace` | seconds to wait after each request; default 5 |
| `rounds` | how often to ask at most; default 2 |

## Benchmark

```bash
velopt bench concurrency.cancel_once --quick
```

Many tasks with cleanups of different length are stopped in simulated time. Both ways end every
task. `cleaned_up` counts the tasks whose cleanup ran to its end.

## Time complexity

O(1) work per task. The wait lasts as long as the cleanup, at most `grace` × `rounds`.

## Space complexity

O(1).

## Trade-offs

- Stopping takes as long as the cleanup needs. The loop is quicker because it throws that work
  away.
- For a task without any cleanup both ways do the same.
- `asyncio.TaskGroup` already cancels its members once and waits. Use this for tasks that live
  outside a group.

## Limitations

- A task that swallows `CancelledError` cannot be ended from outside. `ended` is then `False` and
  the task goes on running.
- A cancelled caller is held up to `grace` × `rounds` seconds. If the task is still running then,
  the raised `CancelledError` carries a note that says so.
- `ValueError` for a wrong argument, or when a task passes itself.
- Call it on the event loop that runs the task. It is not thread-safe.

## Tests

`tests/concurrency/cancel_once` covers cleanups of several steps, stubborn tasks, errors during
cleanup, tasks that are already ending, cancelled callers and timeouts around the call.
