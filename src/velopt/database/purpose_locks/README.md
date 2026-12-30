# A lock for each purpose

`database.purpose_locks`

## Problem

Two kinds of work belong to the same order: one numbers its lines, one sends its mail. Each must not
run twice at once, so both lock the order's row with `SELECT ... FOR UPDATE`. Now they also wait for
each other, and for every update of the order, and even a new line waits, because its foreign key
has to look at the locked row.

## When to use it

- Something must run once at a time for a key, and other work on the same key may go on.
- What is to be protected is not one row: a sequence of steps, a gap in a numbering, a file.

## Approach

Lock a name, not a row. PostgreSQL's advisory locks are locks on numbers whose meaning the program
defines. Make the number from the purpose and the key, and take it for the length of the
transaction.

## Baseline implementation

[baseline.py](baseline.py) locks the parent's row for the length of the transaction.

## Optimized implementation

[optimized.py](optimized.py):

1. `lock_number` hashes the purpose and the key to 64 bits. The rule is written down, so programs in
   other languages can take the same lock.
2. `named_lock` opens a transaction, or a savepoint in one that is open, sorts the numbers, and
   takes the locks in that order.
3. `lock_timeout` limits the wait for these locks only. The value it had before is put back.
4. The server releases the locks at the end of the transaction, also when the connection breaks.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import LockBusy, named_lock

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    try:
        with named_lock(connection, "send mail", 4711, wait_seconds=5):
            print("alone with the mail of order 4711")
    except LockBusy:
        print("somebody else is sending it")
```

## Benchmark

```bash
velopt bench database.purpose_locks --quick
```

Eight workers with four purposes work on one parent. Each reads a counter, works for some
milliseconds and writes the counter, which adds up only if equal purposes exclude each other.
`side_by_side` is the largest number of workers inside a lock at once. It needs a server and is
skipped without one.

## Time complexity

O(keys) to lock. What falls is the waiting: from all work on the parent to the work of one purpose.

## Space complexity

One entry in the server's lock table for each key held. That table has a fixed size; do not lock
thousands of keys in one transaction.

## Trade-offs

- **An advisory lock protects only against those who ask for it.** A row lock also stops a careless
  `UPDATE`. If the point is to protect the row's own values, lock the row.
- Taking the lock costs three short statements instead of one.
- If the work is one statement, let the statement do it (`UPDATE ... WHERE ...`) and lock nothing.
- `database.lock_session` is for long jobs that must not keep a transaction open; the lock here ends
  with the transaction on purpose.

## Limitations

- Advisory locks belong to the database, not to a schema, and share one space of numbers with other
  programs. A collision makes two strangers wait for each other, nothing more.
- `wait_seconds` counts for each key. Locks of *different* calls nested in one transaction are taken
  in the order of the calls; if two programs nest them differently, PostgreSQL ends one of them with
  a deadlock error.
- Inside an open transaction the locks last until that one ends, not until the end of the block.
- `LockBusy` (a `TimeoutError`) when the wait is over, `ValueError` without a key or for a bad time,
  `TypeError` for a key that is neither `str` nor `int`. Errors of the block roll it back.
- One connection belongs to one thread at a time. Works through a pooler in transaction mode.

## Tests

`tests/database/purpose_locks` holds a lock and checks from other connections what waits and what
does not: equal and different purposes, equal and different keys, new children of the parent; checks
the release after commit, rollback and a cut connection, opposite orders of keys, nesting, the
restored time limit, and what happens when two names have the same number.
