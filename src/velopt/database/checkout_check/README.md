# Check a connection that was idle

`database.checkout_check`

## Problem

Firewalls, load balancers and server settings cut connections that say nothing for a while. The pool
does not notice. The first caller after a quiet hour gets a dead connection, and its statement fails
although the server is well. Checking before every use hides this, but doubles the statements of a
busy program.

## When to use it

- The load has quiet times, and errors come at the start of the busy ones.
- Something between the program and the server cuts idle connections.
- Callers cannot simply repeat the work.

## Approach

Remember when each connection was last used. A connection that worked a moment ago is handed out as
it is. One that was idle for longer than a limit gets a cheap statement first, and is replaced if it
does not answer. The number of attempts is limited, so that a checkout never works its way through a
whole pool of dead connections.

## Baseline implementation

[baseline.py](baseline.py) hands out what lies in the pool. A dead connection is thrown away after
it failed a caller.

## Optimized implementation

[optimized.py](optimized.py), `CheckedPool`:

- The connection used last is handed out first, so under steady load the same few stay fresh and are
  never checked.
- `trust_seconds` separates fresh from doubtful; `0` checks practically every time.
- A check that fails, or takes longer than `check_seconds`, closes the connection. After `attempts`
  of them the pool opens a new one directly.
- Dead connections are closed in the background, so the caller does not wait for that.

## Usage

```python
import asyncio

from velopt.database import CheckedPool


class Connection:  # stands for your driver's connection
    broken = False

    async def ping(self):
        return True

    async def close(self):
        print("closed")


async def connect():
    return Connection()


async def main():
    pool = CheckedPool(
        connect,
        lambda connection: connection.broken,
        Connection.close,
        check=Connection.ping,
        size=5,
        trust_seconds=30,
    )
    async with pool.connection() as connection:
        print(await connection.ping())
    await pool.close()


asyncio.run(main())
```

Run the example with `velopt demo database.checkout_check`.

## Benchmark

```bash
velopt bench database.checkout_check --quick
```

Two busy phases with a long pause between them, in which every idle connection dies. The answers
must be equal after retries. `failed_calls` counts the errors callers saw, `extra_statements` the
checks. A third variant checks every time.

## Time complexity

O(1) for a fresh connection. At most `attempts` checks and one new connection otherwise.

## Space complexity

One number more for each idle connection.

## Trade-offs

- The first use after a pause takes one round trip more.
- Checking every time is safer still, and doubles the statements.
- If the caller can repeat its work safely, letting it fail and retry needs no check at all.
- Many pools have this built in; psycopg's pool, for example, takes a `check` function, which runs
  every time. Use that when one more round trip for each checkout does not matter.

## Limitations

- A connection can still die between the check and the caller's statement, or within
  `trust_seconds`. Errors get rare, not impossible.
- `is_broken` must answer from memory, like psycopg's `connection.broken`.
- An error while opening a connection reaches the caller; the pool does not retry.
- For one event loop, not for threads. A cancelled caller leaves nothing behind; a connection whose
  check it cut short is closed. `close()` waits for borrowed connections.

## Tests

`tests/database/checkout_check` uses a simulated server and clock: dead connections after a pause,
exact numbers of statements for fresh and idle ones, the limit on attempts, a check that hangs, a
server that is away, and cancellation at many points.
