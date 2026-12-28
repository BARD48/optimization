# Sweep out dead connections together

`database.dead_sweep`

## Problem

A database server restarts, or a firewall drops all connections. The pool still holds its idle
connections and hands them out one after the other. Each one fails one caller, so a pool of twenty
turns a restart of two seconds into twenty errors that trickle in over minutes.

## When to use it

- The pool keeps many idle connections, and they usually die together.
- Checking each connection before each use costs too much.
- Your driver tells you, without a statement, that a connection broke.

## Approach

Do not check anything while all is well. When a connection comes back broken, suspect all the
others: take the idle ones out of the pool, send one cheap statement on each at the same time, keep
those that answer, close the rest. Callers that arrive meanwhile wait for the result of this one
sweep.

## Baseline implementation

[baseline.py](baseline.py) is a small pool that throws away the connection that failed, and no
other.

## Optimized implementation

[optimized.py](optimized.py), `SweepingPool`:

- A connection that comes back broken starts a sweep, unless one is running or the connection was
  opened before the last one.
- There is one sweeper task at most. It ends when nothing is left to check.
- Each connection remembers the last sweep it survived. One that was in use during a sweep is
  checked when it comes back, before anybody else gets it.
- Checks and closes have a time limit, so a server that is away cannot block the pool.

## Usage

```python
import asyncio

from velopt.database import SweepingPool


class Connection:  # stands for your driver's connection
    broken = False

    async def ping(self):
        return True

    async def close(self):
        print("closed")


async def connect():
    return Connection()


async def main():
    pool = SweepingPool(
        connect,
        lambda connection: connection.broken,
        Connection.close,
        check=Connection.ping,
        size=5,
    )
    async with pool.connection() as connection:
        print(await connection.ping())
    await pool.close()


asyncio.run(main())
```

Run the example with `velopt demo database.dead_sweep`.

## Benchmark

```bash
velopt bench database.dead_sweep --quick
```

A full pool, a simulated restart, then a row of calls that are repeated when they fail. The answers
must be equal. `failed_calls` counts the errors callers saw; `statements_before` shows that a
healthy pool sends no extra statement.

## Time complexity

O(1) for a checkout. A sweep sends one statement for each idle connection, all at once, so it takes
about one round trip.

## Space complexity

O(n) for `n` connections; one more task while a sweep runs.

## Trade-offs

- The first caller after a restart still gets an error. To hide that one too, check connections that
  were idle for a while (`database.checkout_check`), which costs a statement now and then.
- One connection that breaks for a reason of its own makes the pool check all the others once.
- With one or two connections there is nothing to gain.

## Limitations

- `is_broken` must answer from memory. With psycopg that is `connection.broken`; a driver that
  cannot tell needs a wrapper that remembers connection errors.
- The pool does not retry the failed work: only the caller knows whether that is safe.
- While a sweep runs, new callers wait for it, at most `check_seconds` for the checks and the same
  for closing.
- For one event loop, not for threads. A cancelled caller gives its connection back. `close()` waits
  for borrowed connections; put a time limit around it if that can take long.

## Tests

`tests/database/dead_sweep` counts the errors after a restart, shows that a healthy pool sends
nothing extra, that only one sweep runs however many callers fail together, that live connections
stay, and that a check that hangs, a cancelled caller and closing leave no connection or task
behind.
