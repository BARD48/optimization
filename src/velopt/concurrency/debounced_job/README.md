# Debounced job

`concurrency.debounced_job`

## Problem

After each commit a job goes over the whole collection: statistics, an index, a summary, a cache.
Commits come in bursts, and every run but the last of a burst is out of date before it ends.

## When to use it

- One run covers any number of events, because the job looks at the present state and not at the
  event.
- The job costs far more than noting an event.
- The result may be late by a window.

## Approach

An event only says "this key needs a run". The first one opens a window, and at its end a single
run covers everything that happened in it.

## Baseline implementation

[baseline.py](baseline.py) starts the job for every event. Runs of the same key wait for each
other.

## Optimized implementation

[optimized.py](optimized.py):

1. `event(key)` marks the key and, if it has none, starts a task for it.
2. The task waits for the window to end, removes the mark and runs the job. As the mark goes
   before the job begins, an event during the run sets it again.
3. If the key is marked after the run, another window and another run follow. Otherwise the task
   ends, and nothing is remembered about the key.
4. `aclose()` ends all windows at once and runs what is marked; `aclose(flush=False)` drops it.

## Usage

```python
import asyncio

from velopt.concurrency import DebouncedJob


async def rebuild_statistics(collection):
    print("rebuilding", collection)


async def main():
    async with DebouncedJob(rebuild_statistics, window=0.05) as job:
        for _ in range(100):
            job.event("books")  # after each commit
        job.event("films")


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `job` | async function that takes the key |
| `window` | seconds from the first event to the run |
| `on_error` | called with key and exception; default: this module's logger |

## Benchmark

```bash
velopt bench concurrency.debounced_job --quick
```

Bursts of commits to several collections. The job really counts all stored words, and the final
statistics must be equal. `runs` says how often it ran.

## Time complexity

O(1) for each event. Runs: at most one for each key and window instead of one for each event.

## Space complexity

O(keys with a pending or running job).

## Trade-offs

- The result is late by up to `window` seconds plus the run. A reader that needs it at once must
  start the job itself.
- With rare events nothing is saved, and every run is late.
- The window is fixed and not extended by further events. A classic debounce, which waits for
  silence, saves more in long bursts but can put the run off without end.

## Limitations

- Marks live in memory. After a crash they are gone, so a job that must happen needs a mark in the
  database as well.
- A failed run is not repeated until the next event of its key.
- Different keys run at the same time. If their number is large, put a semaphore into the job.
- `event` after closing raises `RuntimeError`; a window that is not positive raises `ValueError`.
- If `aclose` is cancelled, running jobs are cancelled and waited for.
- For one event loop. From another thread use `loop.call_soon_threadsafe(job.event, key)`.

## Tests

`tests/concurrency/debounced_job` checks random events: each is followed by a run that starts
after it, and no two runs of a key overlap. It also covers events during a run, both ways of
closing, errors, and cancellation.
