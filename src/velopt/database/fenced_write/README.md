# Write only while the lock is held

`database.fenced_write`

## Problem

A job takes an advisory lock on one connection, works for a while, and writes on another. If the
lock's session ends in between, the server gives the lock to the next worker, but the first one
knows nothing. It writes too, and overwrites what the new owner has done. Asking "do I still have
it?" before the write does not help enough: the answer can be out of date when the write arrives.

## When to use it

- A session-level advisory lock guards work that writes at its end, or several times.
- The lock and the writes are on different connections.
- A late write does harm: it brings back old data, or sends something twice.

## Approach

Ask inside the transaction that writes. All writers of one item first take a transaction lock, so
only one of them is between "check" and "commit" at any time. Then the transaction asks `pg_locks`
whether the session that locked the item still does. If not, it ends before the first write.

## Baseline implementation

[baseline.py](baseline.py) opens a transaction and writes, because the job took the lock when it
started.

## Optimized implementation

[optimized.py](optimized.py) offers one context manager, `fenced(connection, key, session_pid)`:

1. It opens a transaction and refuses a connection that is already in one.
2. It takes `pg_advisory_xact_lock` on the same number in the two-integer key space, which never
   meets the job's own lock.
3. It looks for a granted lock of that key, in this database, held by that session.
4. It raises `LockLost` when there is none, and never takes the lock again on its own.

If the lock is lost after step 3, the block may still commit. The next owner's fenced transaction
waits for that commit, so it sees the result and has the last word.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import asyncio
import os

import psycopg

from velopt.database import LockLost, fenced

DSN = os.environ["VELOPT_TEST_DSN"]
KEY = 4712


async def main():
    connect = psycopg.AsyncConnection.connect
    async with (
        await connect(DSN, autocommit=True) as holder,
        await connect(DSN, autocommit=True) as writer,
    ):
        await holder.execute("SELECT pg_advisory_lock(%s::bigint)", (KEY,))
        async with fenced(writer, KEY, holder.info.backend_pid):
            await writer.execute("SELECT 'the writes go here'")
        await holder.execute("SELECT pg_advisory_unlock(%s::bigint)", (KEY,))
        try:
            async with fenced(writer, KEY, holder.info.backend_pid):
                print("never reached")
        except LockLost as error:
            print(error)


# The selector loop is what psycopg needs on Windows; elsewhere asyncio.run(main()) is enough.
with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
    runner.run(main())
```

`database.lock_session` gives both numbers: `lock.key` and `lock.session_pid`. Run the example with
`velopt demo database.fenced_write`.

## Benchmark

```bash
velopt bench database.fenced_write --quick
```

The same rows are written with and without the check and must be equal. Then a job without the lock
tries to write: `late_writes` says how many times it succeeded. It needs a server and is skipped
without one.

## Time complexity

Two statements more for each transaction. Reading `pg_locks` is O(l) in the number of locks the
whole server holds at that moment.

## Space complexity

One transaction lock for the time of the transaction.

## Trade-offs

- This is protection, not speed: every write transaction costs two more round trips.
- `pg_locks` briefly stops the server's lock table. For thousands of small transactions a second,
  prefer a number that grows with each lock holder, stored in the row and compared in the `UPDATE`.
- If the work fits in one transaction, take `pg_advisory_xact_lock` or `SELECT ... FOR UPDATE` in
  it, and there is nothing to lose.

## Limitations

- It works only when every writer of the item uses `fenced` with the same key.
- Lock and write must be in the same database of the same server.
- The check knows a session by its process number. The server can give a number again after a
  session has ended; a new session with the same number *and* the same lock would pass.
- Use the default isolation level, READ COMMITTED. A stricter level takes its snapshot while the
  transaction waits for its turn, so it can miss the last write of the previous owner.
- Values read before the block may be out of date; read again inside it what the write depends on.
- `LockLost` means: stop the job. Do not retry with the same session. Cancellation and errors roll
  back.

## Tests

`tests/database/fenced_write` runs against a real server. It terminates the lock's session before
the transaction, between check and commit, and after another worker took over; it checks keys at
both ends of the 64 bit range and that a failed or cancelled block writes nothing.
