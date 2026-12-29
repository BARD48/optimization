# Borrow a connection per step

`database.short_hold`

## Problem

A job takes a connection from the pool, reads something, asks another service, and writes the
answer. The connection does nothing while the service thinks, but nobody else can have it. A pool of
ten then serves ten jobs, however short their statements are. It gets worse when a job that holds a
connection needs a second one from the same pool: as soon as every connection is held by such a job,
all of them wait for each other and nothing ever finishes.

## When to use it

- Jobs or requests wait for something that is not the database between two statements.
- Code that holds a connection calls helpers that borrow their own.
- The program stops under load, without an error, and goes on after a restart.

## Approach

Hold a connection for one step: the statements that belong to one transaction, and nothing else.
Give it back before every other wait. Make the two mistakes fail at once, in the first test, and not
under load.

## Baseline implementation

[baseline.py](baseline.py) opens one `async with` block around the whole job.

## Optimized implementation

[optimized.py](optimized.py):

- `StepPool.step()` borrows a connection for one step. It remembers which task holds or awaits one,
  and raises `HoldError` when the same task asks again.
- `StepPool.outside(wait)` runs an external wait, and raises `HoldError` first when the task still
  holds a connection.
- `read_wait_write` is the usual job built from the two.

`StepPool` takes the function that opens the pool's own block, so it works with any async pool.

## Usage

```python
import asyncio
from contextlib import asynccontextmanager

from velopt.database import StepPool, read_wait_write


@asynccontextmanager
async def connection():  # with a real pool: StepPool(pool.connection)
    yield {"price": 20}


async def read(row):
    return row["price"]


async def ask_service(price):
    return price * 2


async def write(row, price):
    row["price"] = price
    return row


async def main():
    steps = StepPool(connection)
    print(await read_wait_write(steps, read, ask_service, write))  # {'price': 40}
    async with steps.step() as row:
        print(row)


asyncio.run(main())
```

Run the example with `velopt demo database.short_hold`.

## Benchmark

```bash
velopt bench database.short_hold --quick
```

The same jobs run on the same small pool, once with the connection held for the whole job and once
per step. The answers must be equal. `idle_but_held` is the largest number of connections that were
out without a statement running on them.

## Time complexity

O(1) extra work per checkout: one look into a set. The number of jobs that make progress at the same
time no longer depends on the size of the pool.

## Space complexity

One set entry for each task that holds or awaits a connection.

## Trade-offs

- More checkouts for each job. With a pool that is seldom full and a service that answers at once,
  there is nothing to win.
- The job is no longer one transaction. What the first step read may have changed when the last one
  writes, so the write must check it, for example with a version column.
- Something that needs one session from start to end (a temporary table, a session-level lock)
  cannot be cut into steps.
- The same rule holds for a slot of a remote system, such as one of a few allowed downloads: give
  it back when the download ends, and bound the local processing with a limit of its own.

## Limitations

- The guard knows tasks. A child task that borrows a connection while its parent holds one and waits
  for it is not detected.
- It sees only checkouts made through the same `StepPool`.
- `HoldError` is a programming error: do not catch and retry it.
- For one event loop, not for threads. Cancellation at any point gives the connection back, as long
  as the pool's own block does.

## Tests

`tests/database/short_hold` compares the results with the baseline, reproduces the standstill with a
small pool and shows that the same pool is enough, checks both guards, and cancels a job at every
point while counting the connections that are still out.
