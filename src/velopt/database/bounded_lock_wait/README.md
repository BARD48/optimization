# A schema change that does not close the table

`database.bounded_lock_wait`

## Problem

Adding a column takes no time, but it needs a lock that excludes everybody. While one long report
reads the table, `ALTER TABLE` waits, and each query that comes after it waits behind it. The table
is closed for as long as the report runs, although nothing has been changed yet. This is how a
harmless migration takes a service down.

## When to use it

- Tables are changed while programs use them.
- Long queries or long transactions happen now and then.
- Several processes may try to apply the same change when they start.

## Approach

Wait for the lock only for a moment. If it does not come, roll back, so that everybody behind can go
on, and try again after a growing, partly random pause. Remember applied changes by name in the same
transaction, so that the change can be started again at any time and runs once.

## Baseline implementation

[baseline.py](baseline.py) runs the statements in a transaction and waits for the lock without a
limit.

## Optimized implementation

[optimized.py](optimized.py), `change_schema(connection, name, statements)`:

- Each attempt is one transaction with a short `lock_timeout`.
- A transaction-level advisory lock lets one process at a time work on the schema. The others step
  back in the same way.
- The change's name is written to a small table together with the change. A second call returns
  `False` and does nothing.
- After `attempts` tries it raises `SchemaBusy`. Nothing has changed then.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import change_schema

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    connection.execute("SET search_path = pg_temp")  # only so that this example leaves nothing
    connection.execute("CREATE TABLE item (id bigint)")
    change = ["ALTER TABLE item ADD COLUMN note text"]
    print(change_schema(connection, "2024-05 item.note", change))  # True
    print(change_schema(connection, "2024-05 item.note", change))  # False
```

Run the example with `velopt demo database.bounded_lock_wait`.

## Benchmark

```bash
velopt bench database.bounded_lock_wait --quick
```

A long query holds its lock while a column is added and another connection reads the table without a
break. The final columns and the rows read must be equal. `longest_read_ms` is the longest time one
short read took, `reads` how many came through. It needs a server and is skipped without one.

## Time complexity

O(attempts) short transactions. The change itself takes as long as its statements.

## Space complexity

One row for each change in the ledger table.

## Trade-offs

- The change is applied later than with an unlimited wait, and not at all when the table is never
  free for a moment. Then find the long transaction first.
- On a table nobody uses, plain `ALTER TABLE` does the same.

## Limitations

- It limits the *wait* for each lock, not the time the lock is *held*. A change that rewrites the
  table (some type changes, a volatile default) keeps everybody out while it works. Split such a
  change into steps.
- Locks that were obtained are kept while the next one is awaited. With several tables in one change
  the waits of others can add up; prefer one table for each change.
- `CREATE INDEX CONCURRENTLY` cannot run in a transaction; see `database.online_index`.
- `statements` are SQL text and must come from the program. A name that was applied is skipped, even
  if its statements have been edited since.
- Errors other than a missing lock or a deadlock are raised at once, after a rollback. `ValueError`
  for a connection that is in a transaction.
- One connection for one thread at a time; any number of processes.

## Tests

`tests/database/bounded_lock_wait` holds a long query open and shows that readers come through
between and during attempts, counts attempts and pauses without sleeping, breaks a change half way,
and lets five processes apply the same change.
