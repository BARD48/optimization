# One connection for a whole job

`database.one_connection_job`

**An experiment, not a recommendation.** It is correct, and only as many jobs run at a time as the
pool has connections.

## Problem

A job has several steps and must not run twice at the same time, so it takes a lock in the database.
A session lock belongs to the connection that took it. When the steps use other connections, the
lock's connection can break while the job goes on writing. If everything happens on one connection,
that cannot be.

## When to use it

- The steps are short database statements with nothing slow in between, or
- there are only a few such jobs, and the pool is much larger than their number.

## Approach

Check out one connection, take the lock in its session, run all steps on it, release the lock, give
it back.

## Baseline implementation

[baseline.py](baseline.py) borrows a connection for each write and gives it back. The lock is held
somewhere else, for example in one session that all jobs share (`database.lock_session`).

## Optimized implementation

[optimized.py](optimized.py), `run_held_job(checkout, locked, key, steps)`. Each `Step` has a
`write(connection, value)` and may have a `prepare()` that works without the database and makes the
value. In both versions the results are the same; only the time a connection is held differs.

## Usage

```python
import asyncio
from contextlib import asynccontextmanager

from experiments.database.one_connection_job import Step, run_held_job


async def main():
    @asynccontextmanager
    async def checkout():
        yield "connection 1"

    @asynccontextmanager
    async def locked(connection, key):
        print("SELECT pg_advisory_lock:", key)
        yield
        print("SELECT pg_advisory_unlock:", key)

    async def ask_a_service():
        return 42

    async def write(connection, value):
        return f"{connection} wrote {value}"

    print(await run_held_job(checkout, locked, "job 7", [Step(write, ask_a_service)]))


asyncio.run(main())
```

## Benchmark

```bash
velopt bench database.one_connection_job --quick
```

Jobs that call a slow service between their writes, and some short queries that use the same pool,
in simulated time. The results must be equal and jobs with the same key must never overlap.
`jobs_at_a_time` and `short_query_wait_s` show the price.

## Time complexity

With a pool of `p` connections, `n` jobs of `t` seconds take about `n * t / p`. When connections are
borrowed for each step, only the time inside the statements counts.

## Space complexity

One connection for each running job, and one for each job that waits for its lock.

## Trade-offs

**Why it is not recommended:** a connection does nothing while the job waits for a service, a file
or a long computation, and nobody else can use it. The size of the pool becomes the limit for the
number of jobs, and all other work that uses the pool waits behind them, even the shortest query. A
larger pool only moves the limit.

What helps instead: borrow for each step (`database.short_hold`), hold all locks in one session
(`database.lock_session`), and let the write itself check that the lock is still there
(`database.fenced_write`).

## Limitations

- A job that waits for its lock already holds a connection. Many jobs with one key can fill the
  pool.
- A step must not ask the same pool for a second connection. When all are held, it waits for ever.
- When the connection is lost, the steps that are done stay done; the job must be able to start
  again.
- It is no transaction: each write is committed as the connection is configured.
- For one event loop.

## Tests

`tests/experiments/database/one_connection_job` checks the order of the steps, that all of them get
the same connection, that lock and connection are given back after an error and a cancellation, that
a lost connection ends the job, and that the pool is the limit.
