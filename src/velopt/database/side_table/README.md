# A side table for the busy column

`database.side_table`

## Problem

One column changes all the time: last seen, view count, progress. The rest of the row is wide and
hardly ever changes. A database stores a row as a unit, so each small change rewrites, and logs, the
whole row or the pages it stands on.

## When to use it

- One or a few columns get most of the updates, and the rows are wide.
- On databases that write new row versions, such as PostgreSQL: also when the table has many
  indexes, because each new version may need new entries in all of them.

## Approach

Move the busy column to a table of its own with the same key. Writes go there. A view joins the two,
so readers see the table as before. A row without an entry shows a default, so nothing has to be
filled in at the start.

## Baseline implementation

[baseline.py](baseline.py) updates the column in the wide row.

## Optimized implementation

[optimized.py](optimized.py) has the class `SideValues`:

- `create()` makes the side table, the view, and two triggers that delete or move a value with its
  row. Without them a new row could inherit the value of an old one with the same key.
- `set_many(pairs)` inserts or updates with one statement per pair, in one transaction. A key that
  has no row is ignored, as an `UPDATE` would do.
- `get(key)` reads one value without touching the wide table.

## Usage

```python
import sqlite3

from velopt.database import SideValues

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, profile TEXT)")
connection.execute("INSERT INTO people (name) VALUES ('Ada'), ('Bo')")

seen = SideValues(connection, "people", "id", "seen", default="never")
seen.create()
seen.set_many([(1, "09:00"), (1, "09:10")])
print(connection.execute(f"SELECT name, seen FROM {seen.view}").fetchall())
print(seen.get(2))
connection.close()
```

An existing column is moved in one transaction: create the side table under a new column name, copy
the values with `set_many`, and stop writing the old column.

## Benchmark

```bash
velopt bench database.side_table --quick
```

Visits to random profiles, committed twenty at a time to a file database. `log_bytes` is the size
of the write-ahead log afterwards.

## Time complexity

O(log rows) for each write in both; the difference is how many bytes a write touches.

## Space complexity

One narrow row for each key that has a value.

## Trade-offs

- Every reader of the column now needs a join. Reading all rows with the column is slower than
  before; reading them without it is unchanged.
- When rows are narrow, or are written as a whole anyway, a side table only adds work: an extra table,
  an extra lookup and an extra check that the row exists.
- Sorting or filtering the wide table by the busy column needs an index on the side table and a
  query that starts there.

## Limitations

- `create()` raises `ValueError` if the table still has a column of that name.
- `INSERT OR REPLACE` on the main table keeps the old side value unless `PRAGMA recursive_triggers`
  is on, since SQLite does not fire delete triggers for replaced rows otherwise.
- The default is written into the view when it is created. Changing it means creating the view
  again.
- `set_many` is all or nothing. Without an open transaction it starts one with `BEGIN IMMEDIATE`
  and may wait for another writer up to the connection's `timeout`.
- Bad names raise `ValueError`, errors of the database `sqlite3.Error`. One connection, one thread
  at a time.

## Tests

`tests/database/side_table` applies random updates, inserts, deletes and key changes to both designs
and compares what the view shows; covers defaults against stored `None`, unknown keys, reused keys,
errors, and that the wide row is not written.
