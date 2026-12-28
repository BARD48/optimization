# Compute a relation when it changes

`database.precompute_on_write`

## Problem

A table holds versions of documents, prices or rules. Nearly every query wants current ones only, and
finds out by joining the table with itself: is there a newer version in the same series? The same
question is answered again for every row in every query, although the answer changes only when a
version is written.

## When to use it

- A relation between rows of the same or another table is read far more often than it changes.
- Deriving it takes a join, a window function or a costly comparison.
- The answer must be right at once, not after the next refresh.

## Approach

Store the relation as rows of its own, and let the write keep it right. A relation has two sides: the
older version may arrive after the newer one, so a write on either side must repair the links.

## Baseline implementation

[baseline.py](baseline.py) looks for a newer version with a correlated subquery in each query. It has
the index that makes this as short as possible.

## Optimized implementation

[optimized.py](optimized.py) has the class `VersionLinks`:

- `install()` creates the table `<table>_links (key, newer)`, the indexes and three triggers, and
  computes all links, in one transaction.
- A trigger repairs only the neighbours of the written row: the version before it and the row itself.
  An update counts as removing the old place and inserting the new one.
- `current(columns)` starts from the links without a successor, through a partial index.
- `rebuild()` computes everything again with one window function.

## Usage

```python
import sqlite3

from velopt.database import VersionLinks

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE rules (id INTEGER PRIMARY KEY, title TEXT, year INTEGER)")
links = VersionLinks(connection, "rules", key="id", series="title", version="year")
links.install()
connection.execute("INSERT INTO rules (title, year) VALUES ('parking', 2024), ('parking', 2019)")
print(links.current(["id", "year"]), links.newer(2))
connection.close()
```

## Benchmark

```bash
velopt bench database.precompute_on_write --quick
```

Ten writes, a list of all current versions and a hundred single questions. `vm_steps` counts the
instructions the database executed, triggers included.

## Time complexity

Read: O(1) lookup per answer, O(current rows) for the list, against O(all rows) lookups. Write: three
to four index lookups more.

## Space complexity

One link for each row, and the indexes.

## Trade-offs

- Every write gets slower. A table that is written more than read should stay without links.
- For a table of a few hundred rows, or queries for one series at a time, the subquery with its index
  is good enough.
- The logic sits in triggers, where it is easy to overlook. If all writes go through one function,
  call the same statements there.
- A materialized view or a nightly job is simpler if the answer may be late.

## Limitations

- `INSERT OR REPLACE` removes a row without a delete trigger unless `PRAGMA recursive_triggers` is
  on. Use `ON CONFLICT ... DO UPDATE`, or call `rebuild()`.
- After bulk loads with triggers dropped, call `rebuild()`. It holds the write lock while it runs.
- `key` must be unique. A row whose series or version is NULL has no successor, so it counts as
  current.
- Needs window functions and pairs in comparisons: SQLite 3.25.
- Bad names raise `ValueError`, errors of the database `sqlite3.Error`, and a failed trigger
  undoes the write that fired it.
- Other databases: the same design. With concurrent writers, two transactions can insert
  neighbours without seeing each other; lock the series first.

## Tests

`tests/database/precompute_on_write` compares with the query after each of many random inserts,
updates, key changes, deletes, statements over several rows and rollbacks, with NULLs and equal
versions; covers both orders of arrival, rows written without triggers followed by `rebuild()`, and
that a write touches only its neighbours.
