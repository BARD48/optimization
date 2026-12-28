# A larger pool against waiting

`database.larger_pool`

**An experiment, not a recommendation.** It is safe, and when the server is busy it does not finish
anything earlier.

## Problem

Callers wait for a connection. The pool looks too small, so why not let it have twice as many while
somebody waits?

## When to use it

Only when the server has something left to give:

- the statements wait for disks, locks or other machines, and the processors of the server are idle;
- connections are held while the program does something else, and that cannot be changed;
- there are rare short bursts, and the server is far below its limits during them.

Try it with a load test and look at finished queries per second, not at the wait in the pool.

## Approach

A normal size and an overflow. While all connections are in use and somebody waits, more are opened.
They are closed when nobody waits any more.

## Baseline implementation

[baseline.py](baseline.py) has a fixed number of connections.

## Optimized implementation

[optimized.py](optimized.py), `OverflowPool(connect, close, size, overflow=None)`:

1. `async with pool.lease() as connection:` waits for a place among `size + overflow`.
2. It takes an idle connection or opens one.
3. Afterwards, connections above `size` are closed unless somebody waits. After an error in the
   block its connection is closed in any case.

## Usage

```python
import asyncio

from experiments.database.larger_pool import OverflowPool


async def main():
    async def connect():
        return object()

    async def close(connection):
        await asyncio.sleep(0)

    pool = OverflowPool(connect, close, size=2, overflow=2)

    async def query():
        async with pool.lease():
            await asyncio.sleep(0.001)

    await asyncio.gather(*(query() for _ in range(10)))
    print(pool.peak, pool.idle)  # 4 2
    await pool.aclose()


asyncio.run(main())
```

## Benchmark

```bash
velopt bench database.larger_pool --quick
```

Bursts of queries in simulated time, for a server whose processors are the limit. `queries_per_s` is
the throughput, `waited_in_pool_s` what the pool's statistics would show, `server_work_s` the
processor time the server needed. The cost of a switch between statements is an assumption of the
simulation, not a measurement.

## Time complexity

O(1) for each lease, plus opening and closing the additional connections again for each burst.

## Space complexity

O(size + overflow) connections. Each of them is a process with memory of its own on a PostgreSQL
server.

## Trade-offs

**Why it is not recommended:** the wait does not become shorter, it moves. A server with a few
processors that are all busy finishes the same number of queries for twice as many connections; each
one takes about twice as long, and the switches between them come on top. The pool's figures can
look better, because a part of the queue is now inside the server, where nobody sees it and where
every waiting query already holds memory and locks. Other programs that use the same server become
slower.

What helps instead: shorter holds (`database.short_hold`), fewer and faster queries, and a limit on
the work that is let in.

## Limitations

- The server's own limit counts the connections of all programs; see `database.connection_budget`.
- An idle connection is not checked before it is used.
- `ValueError` for a size below 1 or a negative overflow.
- For one event loop. It is not thread-safe.

## Tests

`tests/experiments/database/larger_pool` checks that the pool never exceeds its limits, that
additional connections go when nobody waits, that errors and cancellation at every stage give the
place back, and that throughput is the same for a server that is busy anyway.
