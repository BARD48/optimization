# Poll as often as things happen

`io.adaptive_poll`

## Problem

A program asks every few seconds whether there is something new. Most of the time there is not,
and the server answers thousands of empty questions. When something does happen, the interval is
too long. It also asks when no one looks at the result.

## When to use it

- The other side offers no notification, only a question that can be repeated.
- Events come in bursts with quiet times between them.

## Approach

After a find, ask again soon. After each empty answer, wait longer, up to a limit. Let anyone who
knows better cause a poll at once, and stop while nobody watches.

## Baseline implementation

[baseline.py](baseline.py) polls and sleeps for a fixed interval, for ever.

## Optimized implementation

[optimized.py](optimized.py) keeps calculation and waiting apart:

- `PollSchedule` is only arithmetic: `after(found)` returns the next pause. A little of each pause
  is taken off at random, so that clients that started together drift apart.
- `Poller` runs an async check by that schedule. `watching()` is a context manager for whoever
  needs the result; without one inside there are no polls. `wake()` polls at once. The next poll
  starts after the last one has ended, never beside it.

## Usage

```python
from velopt.io import PollSchedule

schedule = PollSchedule(shortest=1, longest=60, jitter=0)
print([schedule.after(found) for found in (True, False, False, False, True)])
```

With the runner:

```python
import asyncio

from velopt.io import Poller, PollSchedule


async def main():
    news = asyncio.Queue()
    for item in ("first", "second"):
        news.put_nowait(item)

    async def check() -> bool:
        if news.empty():
            return False
        print("found", news.get_nowait())
        if news.empty():
            finished.set()
        return True

    finished = asyncio.Event()
    poller = Poller(check, PollSchedule(0.01, 1.0))
    async with asyncio.TaskGroup() as tasks:
        running = tasks.create_task(poller.run())
        with poller.watching():
            await finished.wait()
        running.cancel()


asyncio.run(main())
```

## Benchmark

```bash
velopt bench io.adaptive_poll --quick
```

Hours with one busy stretch of a few minutes each are polled in simulated time. All variants must
find the same events in the same order; polls and the mean time an event waited are reported.

## Time complexity

O(1) per poll. In a quiet time the number of polls falls to one per `longest`.

## Space complexity

O(1).

## Trade-offs

- The first events after a quiet time wait up to `longest`. When the busy times are short, that
  start dominates and a fixed interval finds things sooner. Choose `longest` by what a user
  accepts, or call `wake()` when an action makes news likely.
- For events that come evenly a fixed interval is as good and simpler.
- The pause can also grow with what a poll costs: after an answer that was slow or large, wait at
  least in proportion to its time or size. `PollSchedule` does not measure this; sleep the longer
  of the two in a loop of your own.
- If the other side can notify (a webhook, a stream, long polling), that beats any polling.
- Slow down after consecutive errors as well (return `False` for them), show the data as old while
  they last, and do not ask for what nobody sees: enter `watching()` only while it is on view.

## Limitations

- An exception from `check` ends `run()`. Catch what should only count as an empty answer, and
  return `False` for it.
- A `check` that hangs stops the polling. Put a timeout into it.
- `RuntimeError` for a second `run()` at the same time; `ValueError` for wrong numbers.
- `wake()` and `watching()` belong to the event loop of `run()`; from a thread use
  `loop.call_soon_threadsafe`. A `PollSchedule` belongs to one poller.
- Cancelling `run()` cancels a `check` that is running.

## Tests

`tests/io/adaptive_poll` covers growth, limits and jitter of the schedule, and with a clock that
only moves when it is told: no overlapping polls, waking before, during and after a poll, no polls
without a watcher, errors and cancellation.
