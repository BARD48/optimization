# Cooperative slices

`concurrency.cooperative_slices`

## Problem

A coroutine builds an answer from many rows in an ordinary loop. Each step is tiny, but there is no
`await` between them, so the event loop is blocked for the whole time. Adding `await
asyncio.sleep(0)` to each step makes the loop much slower; adding it to every hundredth step is a
guess that is wrong as soon as the rows change.

## When to use it

- A long loop in pure Python runs inside a coroutine, step by step.
- It uses objects that cannot easily be sent to another process, or that belong to the event loop.
- Other tasks should not wait longer than a few milliseconds.

## Approach

Look at a clock before each step, and give way when a budget of time is used up. Cheap steps are
then grouped by the thousand and expensive ones are not grouped at all, without any setting for it.

## Baseline implementation

[baseline.py](baseline.py): a list comprehension inside a coroutine.

## Optimized implementation

[optimized.py](optimized.py) is an async generator that hands out the items of any iterable. Before
each item it reads the clock. If the budget is used up, it awaits `asyncio.sleep(0)`, which lets
the event loop make one full turn, and starts a new budget after it. The clock can be replaced in
tests.

## Usage

```python
import asyncio
from velopt.concurrency import sliced


async def main():
    total = 0
    async for number in sliced(range(100_000), budget=0.005):
        total += number * number
    print(total)


asyncio.run(main())
```

`budget` is in seconds; 0 gives way before every item but the first. Run the example with
`velopt demo concurrency.cooperative_slices`.

## Benchmark

```bash
velopt bench concurrency.cooperative_slices --quick
```

Records are turned into lines of text, with a plain loop, with two budgets, and with a pause at
every item. The lines are compared. `longest_gap_ms` is the longest time in which another task
could not run; the time shows what the pauses cost.

## Time complexity

O(n), with one clock reading and one step of an async generator for each item, and one turn of the
event loop for each budget.

## Space complexity

O(1). Items are read one at a time.

## Trade-offs

- The work itself gets slower, not faster: each item pays for the clock and the generator. If an
  item is only an addition, pass small groups of items and loop over each group.
- The total time also contains what other tasks do in the pauses.
- Work that can be sent away should go to a process, which leaves the loop entirely free
  (`run_heavy` in this package). Slices are for work that has to stay.

## Limitations

- A single slow item is not interrupted. One stretch lasts up to the budget plus one item.
- Other tasks run during a pause and may change data that the loop reads. Finish what must be
  consistent within one item.
- Cancellation arrives at the next pause, not earlier.
- For one event loop. An error from the items or from the loop's body is raised unchanged.
- After `break`, the event loop finalizes the generator in its next turns. It holds nothing but
  the iterator.
- A negative `budget` is a `ValueError`.

## Tests

`tests/concurrency/cooperative_slices` uses a clock that moves only with the work. It checks the
length of every stretch for even and random costs, equal results, lazy reading, cancellation at a
pause, and errors.
