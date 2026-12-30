# Reason of an end

`concurrency.effect_reason`

## Problem

"How many jobs did we lose yesterday, and why?" In asyncio every stop arrives as the same
`CancelledError`: the client has left, the time was over, or the service was shut down. Counters in
several places then disagree. The shutdown counts what it stops, the jobs count the same ends again
as given up by the caller, and a time limit deep inside of a job looks like its own deadline.

## When to use it

- Jobs can be stopped for several reasons, and somebody has to react differently to each.
- The figures must add up: what was started has ended or is running.
- The jobs are asyncio code on one event loop.

## Approach

Whoever stops a job notes the reason before cancelling it. The end is counted in one place, when
the job leaves its `async with` block, by what really happened there.

## Baseline implementation

[baseline.py](baseline.py) counts wherever an end is noticed: in the shutdown, and in an `except`
clause for each kind of error.

## Optimized implementation

[optimized.py](optimized.py):

1. `job()` counts a start and, if there is a `timeout`, sets a timer.
2. The timer and `shutdown()` write their reason into the job, unless there is one already, and
   cancel its task.
3. On leaving, the end is `done`, `failed` or, for a `CancelledError`, the noted reason. Without a
   noted reason, it is the caller's cancellation.
4. A deadline or shutdown becomes `JobCancelled(reason)`, so the code around the job can go on. The
   request is taken back with `Task.uncancel()`, as `asyncio.timeout` does. If the caller has
   cancelled as well, its `CancelledError` goes on.

`concurrency.cancel_once` is about stopping a task properly; this is about knowing why it ended.

## Usage

```python
import asyncio

from velopt.concurrency import JobCancelled, JobEnds


async def main():
    ends = JobEnds()

    async def work(seconds):
        try:
            async with ends.job(timeout=0.05):
                await asyncio.sleep(seconds)
        except JobCancelled as error:
            return error.reason

    given_up = asyncio.create_task(work(1))
    await asyncio.sleep(0)
    given_up.cancel()
    print(await asyncio.gather(work(0), work(1), given_up, return_exceptions=True))
    print(ends.started, {end: count for end, count in ends.counts.items() if count})


asyncio.run(main())
```

| Name | Meaning |
|---|---|
| `job(timeout=...)` | the block is one job; `None` means without a deadline |
| `shutdown()` | stops all running jobs and refuses new ones; does not wait |
| `counts` | `done`, `failed`, and `cancelled by` caller, deadline or shutdown |
| `started`, `running` | `started == running + sum(counts.values())` at any time |

## Benchmark

```bash
velopt bench concurrency.effect_reason --quick
```

Jobs finish, fail, exceed their deadline, are given up or are stopped at the end, in simulated
time. The same jobs must be done with both ways of counting. `off_by` compares the figures with how
the jobs really ended.

## Time complexity

O(1) for each job. `shutdown` is O(running jobs).

## Space complexity

O(running jobs).

## Trade-offs

- If a job can only finish or fail, two counters do.
- It adds a little work to each job, which matters only for jobs of a few microseconds.
- The reasons are fixed. For more detail, log the error next to the count.

## Limitations

- What counts is how the block ended. A job that finishes although it was cancelled is `done`, one
  whose cleanup raises an error is `failed`.
- If several want to stop a job, the first one of deadline and shutdown is the reason. It also
  comes before a cancellation by the caller, whose time is not known.
- Two ends within one step of the event loop's clock are the same moment for it, and either may
  win. The job is counted once all the same.
- `failed` also means that something the job awaited was cancelled, but not the job.
- A job that ignores cancellation goes on, and `running` shows it.
- `JobCancelled` from `job()` after `shutdown()`; such jobs are neither started nor counted.
  `ValueError` for a negative timeout, `RuntimeError` outside of a task.
- One event loop. Not thread-safe: call `shutdown` with `loop.call_soon_threadsafe` from elsewhere.

## Tests

`tests/concurrency/effect_reason` covers each end, random mixtures against the truth, two reasons
at once, jobs that swallow a cancellation or fail in their cleanup, nested jobs, a job that shuts
everything down itself, and that no cancellation is left in the task.
