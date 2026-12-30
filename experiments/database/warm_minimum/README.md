# Many connections kept ready

`database.warm_minimum`

**An experiment, not a recommendation.** It is safe. The first burst hardly profits, and the
connections cost something all the time.

## Problem

The first requests after a start, or after a quiet time, open connections and wait for that. A pool
that always holds many of them ready has done it before.

## When to use it

- Opening a connection is really slow (a distant server, a slow login), a request is very short, and
  the first requests after a start matter.
- There is one program, and the server has far more connections than it needs.

Then set `minimum` to what a usual burst needs, not to the size of the pool.

## Approach

Open the minimum at the start, all at the same time, and replace a connection that is lost.

## Baseline implementation

[baseline.py](baseline.py) opens one connection at the start, which finds a wrong address or
password, and every other one when it is needed.

## Optimized implementation

[optimized.py](optimized.py), `WarmPool(connect, close, size, minimum=size)`:

1. `await pool.start()` opens the minimum. If one of them fails, the others are closed and the error
   is raised.
2. `async with pool.lease() as connection:` takes an idle connection, or opens one up to `size`.
3. After an error in the block the connection is closed, and replaced if there are fewer than the
   minimum.

## Usage

```python
import asyncio

from experiments.database.warm_minimum import WarmPool


async def main():
    async def connect():
        await asyncio.sleep(0.001)
        return object()

    async def close(connection):
        await asyncio.sleep(0)

    pool = WarmPool(connect, close, size=10, minimum=3)
    await pool.start()
    print(pool.idle)  # 3
    async with pool.lease():
        print(pool.idle, pool.in_use)  # 2 1
    await pool.aclose()


asyncio.run(main())
```

## Benchmark

```bash
velopt bench database.warm_minimum --quick
```

Bursts of requests with quiet times between them, in simulated time. `first_burst_s` and
`later_bursts_s` say how long a burst takes, `idle_connection_s` adds up the seconds that open
connections did nothing.

## Time complexity

The start takes as long as one connection, because all are opened together; the server does the work
of `minimum` logins at that moment. A lease is O(1).

## Space complexity

O(minimum) connections at any time, in every process that has such a pool. On a PostgreSQL server
each one is a process with memory of its own.

## Trade-offs

**Why it is not recommended:** a pool keeps what it has opened, so on demand each connection is
waited for once, and only by the first caller that needs it. A burst then takes longer by about one
login, and no later one does. The warm pool pays for this small gain with idle connections: they
hold memory in the server, count against its limit, and are checked and renewed again and again.
With several programs or processes the minimum is multiplied, and the limit is reached although
nobody does anything.

It also moves the wait instead of removing it: the program is ready only when all connections are
open, and a restart of many programs at once becomes a wave of logins.

What helps instead: a small minimum, connections that are opened on demand, and
`database.idle_shrink` for what a peak has left behind.

## Limitations

- An idle connection can be dead when it is needed; see `database.checkout_check`.
- When a replacement cannot be opened, the pool is smaller than its minimum until the next lease
  opens one.
- Call `start` once, before the first lease.
- `ValueError` when `size` is below 1 or `minimum` is not between 0 and `size`.
- For one event loop. It is not thread-safe.

## Tests

`tests/experiments/database/warm_minimum` checks the number of connections at every stage, a start
that fails in the middle or is cancelled, the replacement of a lost connection, and that only the
first burst is a little earlier.
