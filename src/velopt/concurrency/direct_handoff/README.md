# Direct hand-over of a slot

`concurrency.direct_handoff`

## Problem

A self-made semaphore counts free slots. `release` adds one and wakes the first waiting task. But
the woken task runs only later. Until then the counter says that a slot is free, and any task that
comes along takes it. A task that releases and asks again at once can keep the slot for a long time
while others wait, although the code looks fair.

## When to use it

- You write a limiter of your own (with priorities, shares, or limits for each key) and need its
  core to be right.
- Order matters: nobody who came later should be served earlier.
- You want to see how many slots are held and how many tasks wait.

## Approach

Do not free the slot and then look for somebody. Give it to the first in line while it is still
taken. The number of slots in use does not change, so there is no moment in which a newcomer could
find a free one.

## Baseline implementation

[baseline.py](baseline.py): counter, wake-up, and a loop in which the woken task tries again.

## Optimized implementation

[optimized.py](optimized.py):

1. `acquire` takes a slot if one is free, which implies that nobody waits. Otherwise it puts a
   future into the line and awaits it.
2. `release` resolves the first future that is not cancelled. That *is* the grant; the woken task
   has nothing left to check. Only if nobody waits is the number of held slots reduced.
3. If a task is cancelled after its grant but before it runs, it releases the slot, and with that
   passes it on. Without this step slots get lost, one at a time, until everything stands still.

## Usage

```python
import asyncio
from velopt.concurrency import HandoffSemaphore


async def main():
    limit = HandoffSemaphore(2)

    async def job(number):
        async with limit:
            print(f"job {number}: {limit.held} running, {limit.waiting} waiting")
            await asyncio.sleep(0)

    await asyncio.gather(*(job(number) for number in range(4)))


asyncio.run(main())
```

Run the example with `velopt demo concurrency.direct_handoff`.

## Benchmark

```bash
velopt bench concurrency.direct_handoff --quick
```

Greedy tasks return for a slot at once, patient ones ask once. All jobs must be done and the limit
must hold. `worst_overtaken` is how many later requests were served before one that waited.
`asyncio.Semaphore` of the running Python takes part as a third variant.

## Time complexity

O(1) for `acquire`, `release` and leaving the line. The baseline can wake a task many times before
it gets a slot.

## Space complexity

O(tasks that wait).

## Trade-offs

- **If all you need is a fair semaphore, use `asyncio.Semaphore`.** Current Python versions serve in
  order as well; early ones had the flaw described here. This module is the small, readable core to
  build other limiters on.
- Strict order has a price: a freed slot is unused until the first in line gets its turn, even if
  another task could go on at once.

## Limitations

- For the tasks of one event loop. Not thread-safe.
- Any task may release, also one that did not acquire. Releasing more often than acquiring is a
  `RuntimeError`.
- Slots are granted in order. With several slots, a task that finds a free one goes on at once and
  can run its first step before one that was woken in the same turn of the loop.
- Not reentrant: a task that asks for a second slot while holding the last one waits for itself.
- No timeout of its own; put `asyncio.timeout` around `acquire`.

## Tests

`tests/concurrency/direct_handoff` shows the overtaking in the baseline and its absence here, checks
order and limit, a cancellation before and after the grant in the same turn of the loop, random
cancellations that must not lose or double a slot, errors, timeouts and wrong use.
