# Measure a write and roll it back

`measurement.rolled_back_write`

## Problem

What does this write path cost on the real data? Running it would change the data, so it is timed on
a small copy, where an update touches a handful of rows and every index fits in the cache.

## When to use it

- The cost depends on the size and shape of the data: updates by condition, triggers, indexes.
- The write code can be called with a connection that you give it.
- A database where holding the write lock for one run is acceptable.

Take `measurement.arm_state_reset`-style resets when the runs must really commit and you restore the
state between them.

## Approach

Open a transaction, run the real code, take the time, roll back. Guard the connection so that the
code cannot commit, and keep the timings in the program, where no rollback reaches.

## Baseline implementation

[baseline.py](baseline.py) copies the schema and the first rows of every table and times the write
on the copy.

## Optimized implementation

[optimized.py](optimized.py): `measure_rolled_back(connection, write, repeats=3)`. On SQLite an
authorizer refuses every `COMMIT` and `ROLLBACK`, whether it comes as SQL or through the driver's
methods; on PostgreSQL psycopg's transaction block refuses the methods and the transaction id is
checked after the run. `digest=sqlite_digest` compares the data before and after.

## Usage

```python
import sqlite3

from velopt.measurement import measure_rolled_back, sqlite_digest

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE item (price INTEGER)")
connection.executemany("INSERT INTO item VALUES (?)", [(n,) for n in range(1000)])
connection.commit()

cost = measure_rolled_back(
    connection,
    lambda db: db.execute("UPDATE item SET price = price + 1").rowcount,
    digest=sqlite_digest,
)
print(cost.result, cost.rows_changed, len(cost.seconds))
connection.close()
```

## Benchmark

```bash
velopt bench measurement.rolled_back_write --quick
```

The same update on a copy of 100 rows a table and on the data. Both leave the data alone;
`rows_changed` shows how much of the work each one saw.

## Time complexity

That of the write, times `repeats`; a `digest` reads the whole database twice.

## Space complexity

The database's journal for the uncommitted pages.

## Trade-offs

- **The commit is not included.** For small writes the flush to disk is most of the price.
- Later repetitions find the pages in the cache.
- The write lock is held while the code runs, and other writers wait.
- The rolled back rows still cost space in PostgreSQL until vacuum removes them.

## Limitations

- Messages, files, caches in memory and calls to other services happen for real: stub them.
- Code that opens its own connection escapes the guard. PostgreSQL sequences advance.
- A raw `COMMIT` on PostgreSQL is noticed after it happened, not prevented.
- On SQLite the authorizer of the connection is replaced during the run and removed afterwards.
- `CommitRefused`, `StateChanged`, `ValueError` for an open transaction or `repeats < 1`.
- One connection, one thread at a time.

## Tests

`tests/measurement/rolled_back_write` covers unchanged state, every way of committing, triggers,
errors, timings with an injected clock, and one PostgreSQL run.
