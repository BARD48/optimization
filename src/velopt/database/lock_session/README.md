# One session for all job locks

`database.lock_session`

## Problem

A PostgreSQL advisory lock is a cheap way to make sure that one job runs once. It belongs to the
session that took it, so a job that locks on a pooled connection keeps that connection until it
ends. Twenty jobs that run for minutes occupy twenty connections that do nothing, and the pool is
empty for everybody else.

## When to use it

- Jobs run for seconds or longer under a session-level advisory lock.
- One process runs several of them at the same time.
- Connections are few, or the pool is sized for short work.

## Approach

A session can hold any number of locks. Give the process one connection of its own for locks, and
nothing else. Two things need care. A session is never refused a lock it already has, so jobs of the
same process must queue in the process before they ask the server. And all locks end with the
session, so every job must be told when it is lost.

## Baseline implementation

[baseline.py](baseline.py) checks a connection out, calls `pg_advisory_lock`, runs the job and
unlocks.

## Optimized implementation

[optimized.py](optimized.py):

- `hold(key)` waits for its turn among the jobs of this process, then asks the server with
  `pg_try_advisory_lock`. Between processes it asks again after a pause that doubles up to a limit.
  A blocking `pg_advisory_lock` would stop the one session for everybody.
- A caller that is cancelled still waits for the answer that is on its way, and gives back what was
  granted.
- When a statement fails or takes too long, nobody knows what the server did. The connection is
  closed, which releases everything, and every lock is marked `lost`.
- `check()` asks the server whether the session lives.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import asyncio
import os

import psycopg

from velopt.database import LockSession

DSN = os.environ["VELOPT_TEST_DSN"]


async def main():
    async with LockSession(lambda: psycopg.AsyncConnection.connect(DSN)) as locks:
        async with locks.hold(4711) as lock:
            print(lock.key, lock.lost)
            await locks.check()  # raises SessionLost when the lock is gone


# The selector loop is what psycopg needs on Windows; elsewhere asyncio.run(main()) is enough.
with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
    runner.run(main())
```

To lock by name, make a number from it, the same way in every program:
`int.from_bytes(hashlib.blake2b(name, digest_size=8).digest(), signed=True)`.

Run the example with `velopt demo database.lock_session`.

## Benchmark

```bash
velopt bench database.lock_session --quick
```

The same jobs, two for each lock, run with one connection per job and with one session for all. The
finished jobs must be the same and no two may overlap. `connections` is what the locks keep busy. It
needs a server and is skipped without one.

## Time complexity

O(1) statements for a lock that is free. While another process holds it, one statement per pause;
the pauses grow, so a wait of `t` seconds costs about `t / longest_pause` statements.

## Space complexity

One connection for the process, and one small entry for each lock that is held or awaited.

## Trade-offs

- All lock statements of the process share one connection, one after the other. For very short jobs
  this is slower than locking on the connection the job uses anyway.
- A free lock is noticed up to `longest_pause` later, where a blocking wait returns at once.
- Between processes there is no order: the first to ask after a release gets the lock.
- For a lock that lasts one transaction, `pg_advisory_xact_lock` on the connection that does the
  work is simpler and better.

## Limitations

- **A lock is a promise with an end.** When the session is cut, another process can take the lock
  while the job here still runs. `lost` and `check()` tell the job; they cannot stop a write that is
  on its way. Protect writes with a check inside their transaction, see `database.fenced_write`.
- It needs a direct connection. A pooler that shares sessions between clients breaks session locks.
- `SessionLost` is raised when the session cannot be used, and at the end of `hold` when the lock
  was lost while the block ran. The next `hold` opens a new session.
- `hold` is not re-entrant: a job that asks again for a key it holds waits for itself.
- For one event loop, not for threads. Cancellation returns after `answer_seconds` at the latest.

## Tests

`tests/database/lock_session` runs against a real server: exclusion of plain `pg_advisory_lock`,
turns and order inside a process, two sessions against each other, growing pauses, a cancel after
the grant and before the answer, an answer that never comes, and a session that is terminated.
