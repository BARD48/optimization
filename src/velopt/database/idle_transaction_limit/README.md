# An end for forgotten transactions

`database.idle_transaction_limit`

## Problem

A program opens a transaction, changes a row, and then waits for a web service, or takes a path on
which nobody commits. The row stays locked for everybody. A connection of the pool is gone. Dead
rows pile up in the *whole* database, because the server must keep every version that this
transaction might still ask for. By default PostgreSQL waits for ever.

## When to use it

- Any program that opens transactions and does something else in between, on purpose or by mistake.
- Locks are sometimes held by sessions that are `idle in transaction`.
- You cannot be sure that every path in the code ends its transaction.

## Approach

Tell the server how long a transaction may be idle. When the time is over it ends the session: the
locks are free at once, and the pool replaces the connection. Set the limit where it cannot be
forgotten, at the role, and check at the start of the program that it is in force.

## Baseline implementation

[baseline.py](baseline.py) just connects. The server's default is no limit.

## Optimized implementation

[optimized.py](optimized.py):

- `guard_role(connection, role, seconds)` sets the limit for all future sessions of a role.
- `guard_session(connection, seconds)` sets it for one session, for example in a pool's `configure`
  function.
- `verify_idle_limit(connection, at_most)` returns the limit in force, and raises `Unguarded` when
  there is none or a longer one.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import Unguarded, guard_session, verify_idle_limit

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    try:
        verify_idle_limit(connection, at_most=60)
    except Unguarded as error:
        print(error)
    guard_session(connection, 30)
    print(verify_idle_limit(connection, at_most=60))  # 30.0
```

Once, as an administrator: `guard_role(connection, "app", 30)`. Run the example with `velopt demo
database.idle_transaction_limit`.

## Benchmark

```bash
velopt bench database.idle_transaction_limit --quick
```

A transaction locks a row and is forgotten; somebody else wants the row. In the end the rows must be
equal. `gave_up` counts how often the waiting side reached its own limit, `mean_wait_ms` how long it
waited. It needs a server and is skipped without one.

## Time complexity

O(1). The server keeps one timer for each session that is idle in a transaction.

## Space complexity

O(1).

## Trade-offs

- It does not repair the program that forgets. Look for the reason; the limit only keeps the damage
  small.
- A limit that is too short hits people who type in a console, and programs that work between two
  statements. Give those a role of their own.

## Limitations

- It counts the time *between* statements. A transaction that is always busy can last for hours;
  `transaction_timeout` (PostgreSQL 17) limits that.
- The program sees the end at its next statement, as
  `psycopg.errors.IdleInTransactionSessionTimeout`, and everything in the transaction is lost. That
  is an `InternalError` and not an `OperationalError`, so check that your retry catches it.
- `guard_role` works for new sessions only. Behind a pooler, the pooler's sessions count.
- Changing a role needs the right to do so. `ValueError` for a limit of zero, which would mean none
  at all.
- `guard_session` inside an open transaction is undone when that transaction rolls back. One
  connection for one thread at a time.

## Tests

`tests/database/idle_transaction_limit` forgets a transaction and waits for the server to end it,
checks that the lock is free and the change undone, that busy transactions and idle sessions are
left alone, that roles pass the limit on, and that a pool goes on with a new connection.
