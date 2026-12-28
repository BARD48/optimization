# Skip a setup that is already applied

`database.skip_applied_setup`

## Problem

A program makes its tables and indexes at every start with statements that may be repeated. On all
starts but the first, nothing is to be done, and still each of them takes the write lock. If ten
processes start together, or a long write is running, they wait for each other for nothing, and a
start can fail with "database is locked".

## When to use it

- A setup of `IF NOT EXISTS` statements runs at the start of a program, a worker or a test.
- Programs start often, several at once, or beside running writers.

## Approach

Read before you write. Keep a digest of the statements that were applied and the definitions of what
they made. If the digest fits and the catalog still holds these definitions, there is nothing to do.

## Baseline implementation

[baseline.py](baseline.py) runs all statements in one transaction at every start.

## Optimized implementation

[optimized.py](optimized.py):

1. Reads the catalog and the stored record, without a write lock. If both fit, it is done.
2. Otherwise it runs the statements once in an empty database in memory. That shows which objects
   they make, and with which definitions.
3. It takes the write lock, looks again, because another start may have been faster, runs the
   statements, and compares the catalog with what step 2 found.
4. If an object still differs, `IF NOT EXISTS` has passed over an old version of it. That is
   reported as `SchemaDrift`, and nothing is changed.

A statement wrapped in `Always` runs every time, for example a setting that belongs to the
connection and not to the file.

## Usage

```python
import sqlite3

from velopt.database import Always, ensure_schema

SETUP = [
    "CREATE TABLE IF NOT EXISTS book (id INTEGER PRIMARY KEY, title TEXT)",
    "CREATE INDEX IF NOT EXISTS book_title ON book (title)",
    Always("PRAGMA foreign_keys = ON"),
]
connection = sqlite3.connect(":memory:")
print(ensure_schema(connection, SETUP))  # reason 'first', 3 statements
print(ensure_schema(connection, SETUP))  # reason 'unchanged', only the PRAGMA
connection.close()
```

## Benchmark

```bash
velopt bench database.skip_applied_setup --quick
```

Five starts on a file that is set up already. The objects must be the same. `write_locks` counts the
transactions that ask for the write lock, `statements` the setup statements that ran. Time is not
the point.

## Time complexity

O(objects in the catalog) reads for an ordinary start, against O(statements), each parsed and
checked, under the write lock.

## Space complexity

One row with the definitions of the objects.

## Trade-offs

- A single process that starts once a day gains nothing worth a table of its own.
- **With no other writer around, hardly any time is saved in SQLite.** Its `IF NOT EXISTS` is cheap,
  and comparing costs something too. What counts is that an ordinary start needs no lock. With a
  database server, each statement that is left out also saves a round trip.
- Use a migration tool when tables change over time. This only guards statements that can be
  repeated; it cannot turn an old table into a new one, and says so with `SchemaDrift`.

## Limitations

- Rows are not watched. If somebody deletes a default row that the setup inserted, it does not come
  back until the statements change.
- A table changed with `ALTER TABLE` has another text in the catalog and counts as different, even
  if a new `CREATE TABLE` would describe the same. White space does not matter.
- The statements must work on an empty database without the functions and files of your connection.
- Statements that cannot run in a transaction, such as `PRAGMA journal_mode`, belong into `Always`.
- Raises `sqlite3.ProgrammingError` inside an open transaction and `sqlite3.OperationalError` for a
  wrong statement or a lock that stays taken. After any error nothing of the setup is applied.
- One connection per thread; any number of processes may start at once.

## Tests

`tests/database/skip_applied_setup` checks the first start, repeated ones, changed statements, each
kind of object lost or altered, and errors in the middle; lets eight threads start at once on one
file; and starts beside a writer that holds the lock, which the usual way cannot.
