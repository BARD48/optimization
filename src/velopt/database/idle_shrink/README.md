# Close the connections nobody needed

`database.idle_shrink`

## Problem

One burst makes a pool open its maximum, and the connections stay for hours. Each costs memory on
the server and counts against its limit, although one or two would do. An idle time limit is meant
to help, but often does not: a health check or a poll takes the connection that waited longest, so
each of them is touched before its limit is reached.

## When to use it

- Load comes in bursts, with long quiet times between them.
- Many processes share one server, and the sum of their pools is close to its limit.
- Opening a connection is cheap enough to do again at the next burst.

## Approach

Do not ask how long each connection was idle. Ask how many were idle all through the last short
period: that many were not needed. Close them, down to a minimum that fits the role of the process.
Hand out the connection used last first, so that steady small use stays on the same few connections.

## Baseline implementation

[baseline.py](baseline.py) opens connections up to a maximum, hands out the one that waited longest,
and keeps them all.

## Optimized implementation

[optimized.py](optimized.py), `ShrinkingPool`:

- It remembers the smallest number of idle connections seen in the current period. At its end that
  many are closed, but at least `minimum` stay.
- The timer is a task that exists only while the pool is above its minimum.
- `peak` is the largest number ever in use at once. Read it after some days and set `maximum` a
  little above, instead of guessing.

## Usage

```python
import asyncio

from velopt.database import ShrinkingPool


class Connection:  # stands for your driver's connection
    broken = False

    async def close(self):
        print("closed")


async def connect():
    return Connection()


async def main():
    pool = ShrinkingPool(
        connect,
        lambda connection: connection.broken,
        Connection.close,
        minimum=1,
        maximum=10,
        period=0.01,
    )
    async with pool.connection(), pool.connection(), pool.connection():
        print(pool.size)  # 3
    await asyncio.sleep(0.1)
    print(pool.size, pool.peak)  # 1 3
    await pool.close()


asyncio.run(main())
```

Run the example with `velopt demo database.idle_shrink`.

## Benchmark

```bash
velopt bench database.idle_shrink --quick
```

A burst, many quiet periods with a few single calls, and a second burst. The answers must be equal.
`connection_periods` adds up the connections open at the end of each period; `opened` shows the
price, the connections opened again.

## Time complexity

O(1) for a checkout. O(k) once in a period to close `k` connections.

## Space complexity

O(n) for the connections that are open, plus one task while there are more than `minimum`.

## Trade-offs

- The next burst waits for new connections. If bursts come more often than every few periods, choose
  a longer period.
- With steady load nothing is ever closed, and nothing is gained.
- `minimum=0` frees everything, and the first call after a pause opens a connection.

## Limitations

- After a burst it takes up to two periods: the one in which the burst ended still needed the
  connections.
- `is_broken` must answer from memory, like psycopg's `connection.broken`. Connections that die
  while idle are not looked for, see `database.checkout_check`.
- An error from `connect` reaches the caller. Errors while closing are ignored.
- For one event loop, not for threads. A cancelled caller leaves nothing behind. `close()` waits for
  borrowed connections.

## Tests

`tests/database/idle_shrink` ends periods by hand instead of waiting: the shrink after a burst,
polls that touch the pool all the time, use in the middle of a period, connections that stay in use,
growth after a shrink, broken connections, cancellation at several points and closing.
