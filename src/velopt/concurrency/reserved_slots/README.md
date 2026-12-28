# Reserved slots for urgent and background work

`concurrency.reserved_slots`

## Problem

Requests of people and background jobs share a limited resource. With one semaphore the background
jobs, which come in thousands, take every slot, and a person waits for the end of a long job. With
strict priority for people the background work stands still as soon as there are enough of them:
the index gets old, the queue grows, and nobody notices.

## When to use it

- Two classes of work share one limit: a service, a pool of connections, a processor.
- Urgent work should begin at once in most cases, and background work must never stop.
- Running jobs are not interrupted, so a slot that is given away is gone for a while.

## Approach

Give two small guarantees. Background work never takes the last slots, so urgent work finds one.
Background work that has fewer than its share is next, so it always moves on. All other slots go to
whoever asks, urgent work first.

## Baseline implementation

[baseline.py](baseline.py): one `asyncio.Semaphore` for both classes.

## Optimized implementation

[optimized.py](optimized.py) has a line for each class and one function with all rules, `_next`:

1. No slot is free: nobody.
2. Background waits and holds fewer than `background_reserved`: background.
3. Urgent work waits: urgent.
4. Background waits and holds fewer than `slots - urgent_reserved`: background.

The function runs whenever somebody asks and whenever a slot is given back. The slot is handed
directly to the first in line, so nobody can take it in between, and a task that is cancelled
after it was served passes the slot on.

## Usage

```python
import asyncio
from velopt.concurrency import PriorityLimiter


async def main():
    limit = PriorityLimiter(4, urgent_reserved=1, background_reserved=1)

    async def rebuild(number):
        async with limit.slot():
            await asyncio.sleep(0.01)

    async with asyncio.TaskGroup() as group:
        for number in range(20):
            group.create_task(rebuild(number))
        await asyncio.sleep(0)
        async with limit.slot(urgent=True):  # does not wait for any of the twenty
            print(f"urgent work begins next to {limit.held(urgent=False)} background jobs")


asyncio.run(main())
```

`urgent_reserved=0, background_reserved=0` is strict priority. Run the example with
`velopt demo concurrency.reserved_slots`.

## Benchmark

```bash
velopt bench concurrency.reserved_slots --quick
```

Long background jobs wait, and for a while more urgent requests come than the slots can serve. All
jobs must be done in every variant. Waits are counted in turns of the event loop;
`background_in_rush` is how many background jobs were finished before the last urgent one.

## Time complexity

O(1) to acquire and to release.

## Space complexity

O(tasks that wait).

## Trade-offs

- **Reserved slots can stand empty.** While there is no urgent work, background work is slower than
  with one semaphore. That is the price for the free slot.
- In a rush of urgent work the background share makes urgent work wait longer than strict priority
  would.
- With very few slots the reserves are a large part of them. With one slot, only one of the two
  guarantees is possible.
- If all jobs are short, a fair queue is enough: nobody waits long for a slot.

## Limitations

- For the tasks of one event loop. Not thread-safe.
- A running background job keeps its slot. If urgent work already holds the reserve, the next
  urgent request waits.
- Slots are granted in order of arrival within a class. A task that finds a free slot goes on at
  once and can run its first step before one that was woken in the same turn of the loop.
- Two classes only. Who may call itself urgent is up to the caller; if everything is urgent, nothing
  is.
- `ValueError` for reserves that do not fit, `RuntimeError` when a class releases more than it
  holds.
- Cancelling is safe at any moment, and an error inside the block gives the slot back.

## Tests

`tests/concurrency/reserved_slots` checks the rules one by one and then all of them together under
random load with cancellations: limits, reserves, no free slot while somebody may have it, and order
within each class. It also covers progress during endless urgent work, cancellations that race with
a grant, errors, and refused settings.
