# Shared poll

`concurrency.shared_poll`

## Problem

Many clients follow the same thing: the progress of a job, a price, the health of a server. Each
of them polls the source on its own timer. The source answers the same question many times in every
interval, and the more people watch, the slower it gets.

## When to use it

- Several tasks of one process poll the same source for the same value.
- The source cannot tell you about changes by itself.
- It is enough for a watcher to see the latest state, not every state.

## Approach

One task polls, and only while somebody watches. It leaves the latest outcome in one place and
wakes whoever waits. Watchers fetch it themselves, so nobody waits for a slow one.

## Baseline implementation

[baseline.py](baseline.py) lets each watcher sleep and ask the source on its own.

## Optimized implementation

[optimized.py](optimized.py):

1. `watch()` counts the watchers. The first one starts the polling task.
2. The task awaits `poll()`, stores the value or the error under a new number, wakes everybody and
   sleeps for `interval`.
3. `next()` returns the latest value if this watcher has not had it, or waits. A new watcher
   therefore gets the last value at once.
4. A failed poll reaches every watcher as `PollFailed`, once. The task goes on polling.
5. The last watcher to leave cancels the task and waits for its end. The value is forgotten, so
   that somebody who comes an hour later does not get it.

## Usage

```python
import asyncio

from velopt.concurrency import SharedPoller


async def read_status():
    return "ready"  # one request to the source


async def main():
    poller = SharedPoller(read_status, interval=0.05)

    async def page():
        async with poller.watch() as states:
            async for state in states:
                if state == "ready":
                    return state

    print(await asyncio.gather(*(page() for _ in range(20))))


asyncio.run(main())
```

An `async for` ends at the first `PollFailed`. To go on after a failure, call `next()` in a loop:

```python
from velopt.concurrency import PollFailed


async def follow(states):
    while True:
        try:
            print(await states.next())
        except PollFailed as error:
            print("source away:", error.__cause__)
```

## Benchmark

```bash
velopt bench concurrency.shared_poll --quick
```

Watchers join at different times and look at a job until it is done, in simulated time. All must
see the last state, within one interval and a poll. `polls` counts the requests to the source.

## Time complexity

One poll in each interval, instead of one for each of n watchers. Waking them is O(n).

## Space complexity

O(1) for the outcome, whatever the number of watchers and however slow they are.

## Trade-offs

- With a single watcher it only adds a task.
- A watcher that is busy during several polls misses the states between. For a complete sequence
  use a log with positions, such as `reliability.deterministic_run_log`.
- All watchers wake at the same moment and may do their own work all at once.
- All get the same object. Do not change it.
- It joins the tasks of one process. Several processes still poll once each.

## Limitations

- `poll` must have a time limit of its own. While it hangs, everybody waits. It must also end
  soon after a cancellation, because the last watcher waits for that.
- The pause begins when a poll has ended, so polls never overlap.
- `RuntimeError` from `next()` once the `async with` block has ended. `ValueError` for an interval
  that is not above 0.
- One event loop. Not thread-safe.

## Tests

`tests/concurrency/shared_poll` covers watchers that come and go at random, one that joins late,
slow and failing ones, errors of the poll, cancellation, a restart during the end of the old task,
and that nothing runs without a watcher.
