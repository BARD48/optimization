# Skip updates that change nothing

`database.skip_noop_update`

## Problem

Imports, synchronisations and "save" buttons send values that are mostly the same as before. The
database writes them all the same: the row, its entries in the indexes of the updated columns, the
log. Triggers fire, "last changed" moves, replicas receive the rows.

## When to use it

- Most of the incoming rows are unchanged.
- The updated columns are indexed, or triggers, replication or caches react to updates.
- You want to know how many rows really changed.

## Approach

Add the comparison to the statement: update the row *where the stored values differ*. It must treat
NULL as a value, because `price <> NULL` is never true.

## Baseline implementation

[baseline.py](baseline.py) runs `UPDATE ... SET ... WHERE id = ?` for each row.

## Optimized implementation

[optimized.py](optimized.py) adds `AND (a IS NOT ? OR b IS NOT ?)`. In SQLite `IS NOT` is the
comparison that knows NULL. `COLLATE BINARY` makes it exact: in a column that ignores case, the
change from `pen` to `Pen` would otherwise look like none. All rows go through one prepared
statement in one transaction, and the function returns the number of rows that changed.

## Usage

```python
import sqlite3

from velopt.database import update_changed

connection = sqlite3.connect(":memory:")
connection.executescript("""
    CREATE TABLE articles (id INTEGER PRIMARY KEY, name TEXT, price REAL);
    INSERT INTO articles VALUES (1, 'pen', 2.5), (2, 'ink', NULL);
""")
incoming = [(1, "pen", 2.5), (2, "ink", 4.0)]
print(update_changed(connection, "articles", "id", ["name", "price"], incoming))
print(update_changed(connection, "articles", "id", ["name", "price"], incoming))
connection.close()
```

## Benchmark

```bash
velopt bench database.skip_noop_update --quick
```

One row in twenty differs. The table is read back and compared in every run. `rows_written` is the
number of rows the statement wrote.

## Time complexity

O(rows) lookups for both; writes only for the rows that differ.

## Space complexity

O(1) in Python. The log grows with the changed rows only.

## Trade-offs

- When most rows do change, the comparison is a small extra cost with nothing in return.
- The stored values have to be read for the comparison. With very long texts, compare a stored
  checksum instead.
- Triggers do not fire for unchanged rows. If something counts on "touched, although unchanged",
  such as a "last seen" date, keep that apart: `database.side_table`.

## Limitations

- Equal means equal to the database: after the column's type was applied, `"4"` equals `4` in an
  `INTEGER` column. In a column without a type, `1` and `1.0` are equal, so that change is not made.
- A key that does not exist is not reported.
- `ValueError` for bad names or no columns, `sqlite3.Error` for refused values; then no row is
  updated.
- Without an open transaction it starts one with `BEGIN IMMEDIATE`, which may wait for another
  writer up to the connection's `timeout`.
- Other databases: `IS DISTINCT FROM` in standard SQL and PostgreSQL, `NOT (a <=> b)` in MySQL.
  PostgreSQL gains more, because each update there leaves an old version of the row to clean up.

## Tests

`tests/database/skip_noop_update` compares the table with the baseline's on random rows, checks the
count against the real differences, covers NULL to value and back, case-insensitive columns, column
types, triggers, missing keys, errors that undo everything, and the caller's transaction.
