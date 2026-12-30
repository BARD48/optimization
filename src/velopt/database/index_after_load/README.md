# Build indexes after the load

`database.index_after_load`

## Problem

A large load goes into a table that has several indexes. Its rows come in no useful order, so every
row changes a different place of every index. For a big load this costs more than the rows
themselves.

## When to use it

- A table is filled for the first time, replaced as a whole, or grows by a large part of its size.
- It has indexes beyond its primary key.
- Readers may keep the old state until the load is complete.

## Approach

Drop the indexes, load the rows, build the indexes from the finished table, refresh the statistics.
Do it in one transaction, so that nobody sees the table half loaded or without its indexes.

## Baseline implementation

[baseline.py](baseline.py) inserts with one prepared statement in one transaction, with the indexes
in place, and refreshes the statistics.

## Optimized implementation

[optimized.py](optimized.py):

1. Reads the definitions of the indexes from the schema. Those that belong to a constraint have
   none and stay.
2. Drops the others, loads the rows, and runs each definition again, unchanged. Partial, unique and
   expression indexes come back as they were.
3. Runs `ANALYZE` for the table and commits. The commit is the moment other connections see it.

## Usage

```python
import sqlite3

from velopt.database import load_then_index

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE word (id INTEGER PRIMARY KEY, text TEXT, uses INTEGER)")
connection.execute("CREATE UNIQUE INDEX word_text ON word (text)")
connection.execute("CREATE INDEX word_uses ON word (uses)")

rows = ((f"word {number}", number * 7919 % 1000) for number in range(5000))
print(load_then_index(connection, "word", ["text", "uses"], rows, replace=True))
connection.close()
```

## Benchmark

```bash
velopt bench database.index_after_load --quick
```

The content of a table with four indexes is replaced. Row count, checksums and the definitions of
the indexes must be equal afterwards.

## Time complexity

O(n log n) both ways. In place, that is n separate searches and changes per index; afterwards it is
one sort and one sequential write per index.

## Space complexity

O(n) temporary space for the sorting of each index, in memory or in a temporary file. In the
write-ahead log the rebuilt indexes are written once in full.

## Trade-offs

- **All rows are indexed again, not only the new ones.** Adding a few rows to a large table this way
  is much slower than a plain insert.
- With no index besides the primary key there is nothing to gain.
- The rows of a table that is loaded in the order of its index are cheap to index in place.
- The write lock is held for the whole load. Other writers wait, as they would for any load in one
  transaction.
- While the indexes are away, triggers and foreign keys of the load that rely on them are slow.

## Limitations

- Readers on other connections go on reading the old state only in WAL mode. With a rollback journal
  they get "database is locked" for a part of the time, but never a half loaded table.
- A row that breaks a unique index is noticed only at the end: `NotUnique` (a
  `sqlite3.IntegrityError`) names the index, and nothing was changed. Constraints written in the
  `CREATE TABLE` are checked at each row, as usual.
- A `UNIQUE INDEX` that is the target of a foreign key cannot be missing during the load; use a
  `UNIQUE` constraint there.
- Only tables of the main database. A bad name or an empty column list raises `ValueError`.
- One connection belongs to one thread at a time.
- PostgreSQL can do the same in one transaction, but dropping an index there locks readers out until
  the commit. Load into a new table, index it, and swap the names in a short transaction instead.

## Tests

`tests/database/index_after_load` compares rows and schema with a load in place, for plain, partial,
expression, collated and unique indexes with odd names; checks that errors in the rows, in a
constraint and in a unique index leave everything as it was, that a second connection sees the old
rows and indexes until the end, and that an outer transaction keeps control.
