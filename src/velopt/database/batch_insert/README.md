# Many rows in one transaction

`database.batch_insert`

## Problem

A loop that inserts and commits row by row makes the database write its log for every row, and
parses and plans nothing new each time. If it fails half way, half of the rows are there.

## When to use it

- Imports, re-indexing, event batches: tens to millions of rows that belong together.
- A partial load would be worse than none.

## Approach

One prepared statement, run for each row, inside one transaction. The commit is paid once.

## Baseline implementation

[baseline.py](baseline.py) runs `INSERT` and `commit()` for each row.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks and quotes the table and column names.
2. Opens a transaction, or a savepoint if the caller already has a transaction.
3. Hands a generator to `executemany`. The generator remembers the position of the row in work, so
   an error can say which row it was. Rows are never collected.
4. Commits, or takes everything back.

## Usage

```python
import sqlite3

from velopt.database import InsertError, insert_many

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
print(insert_many(connection, "items", ("id", "name"), ((n, f"item {n}") for n in range(100))))

try:
    insert_many(connection, "items", ("id", "name"), [(100, "fine"), (7, "taken")])
except InsertError as error:
    print(error.row, error)
print(connection.execute("SELECT count(*) FROM items").fetchone())
connection.close()
```

## Benchmark

```bash
velopt bench database.batch_insert --quick
```

Both variants load the same rows into an empty table of a file database, and the table is read back
and compared. `commits` counts the commits.

## Time complexity

O(rows) for both; the baseline adds one commit per row.

## Space complexity

O(1) rows in Python. The database keeps the changed pages of the transaction until the commit, in its
cache or, when that is full, in the log file.

## Trade-offs

- One transaction holds the write lock for the whole load. For a very large load with other writers
  waiting, call the function once per some ten thousand rows and accept that each call is a unit.
- When each row must be safe as soon as it is accepted, a commit per row is the requirement.
- `sqlite3` runs in the process, so one prepared statement is as good as a multi-row `VALUES` list.
  With a server, each statement is a round trip: there, send many rows per statement, no more than
  the server's parameter limit divided by the number of columns, or use its bulk load (`COPY`).

## Limitations

- `InsertError` has the position of the refused row in `row` and the original error as
  `__cause__`. It is a `sqlite3.DatabaseError`, not an `IntegrityError`.
- An error raised by the `rows` iterable itself passes through unchanged; nothing is inserted.
- Without an open transaction the function starts with `BEGIN IMMEDIATE` and may wait for another
  writer up to the connection's `timeout`, then raise `sqlite3.OperationalError`.
- Names must be plain identifiers; `schema.table` is refused with `ValueError`.
- One connection must not be used by several threads at once. Blocking: in async code, run it in a
  worker thread with a connection of its own.

## Tests

`tests/database/batch_insert` compares the table with the baseline's, and covers generators, empty
input, the number of the refused row, nothing left after an error, a source that fails, the caller's
transaction kept, a second writer, and refused names.
