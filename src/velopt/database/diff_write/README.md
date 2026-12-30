# Write the differences

`database.diff_write`

## Problem

A form with a list inside, tags, order lines, permissions, is saved by deleting all child rows and
inserting the list again. It is easy and correct, but a change to one line rewrites every line and
every index entry, gives all rows new ids, and fires all triggers.

## When to use it

- Lists that are saved often and change little.
- Child rows with several indexes, triggers, or rows that refer to them.
- You want to know what changed.

## Approach

Read the current rows of the parent, compare by key, then delete what is gone, update what differs
and insert what is new.

## Baseline implementation

[baseline.py](baseline.py): `DELETE` for the parent, then `INSERT` for each row.

## Optimized implementation

[optimized.py](optimized.py) checks the wanted rows first (length, keys used twice), so that a bad
list never reaches the database. Inside one transaction it reads the current rows and writes three
groups. Values are compared with their type, because `1`, `1.0` and `True` are equal in Python. The
position in the list can be stored in a column.

## Usage

```python
import sqlite3

from velopt.database import sync_children

connection = sqlite3.connect(":memory:")
connection.execute("""CREATE TABLE lines (
    list INTEGER, item TEXT, amount INTEGER, place INTEGER, PRIMARY KEY (list, item))""")

save = lambda rows: sync_children(
    connection, "lines", "list", 7, ["item", "amount"], rows, order_column="place"
)
print(save([("milk", 1), ("bread", 2), ("tea", 1)]))
print(save([("milk", 1), ("bread", 3), ("soap", 1)]))
print(connection.execute("SELECT item, amount FROM lines ORDER BY place").fetchall())
connection.close()
```

## Benchmark

```bash
velopt bench database.diff_write --quick
```

A list is saved after an edit of one line in fifty, and then the old list again, in a file database.
The stored list is read back and compared each time.
`rows_written` counts inserted, updated and deleted rows.

## Time complexity

O(rows of the parent) to read and compare; writes only for the differences. The baseline writes
every row twice.

## Space complexity

O(rows of the parent), old and new. The baseline holds the new ones.

## Trade-offs

- In a local SQLite file, reading a list costs a good part of what rewriting it costs, so the time
  gained is modest. What shrinks is the writing: log, index entries, triggers, replicated rows.
- When most rows change, or the parent had none, reading first is wasted work.
- Inserting a line at the front of an ordered list moves all positions, so every row is updated. If
  that happens often, store positions with gaps.
- For a handful of short rows without other indexes the difference is too small to matter.
- Rows that stay keep their id and their other columns. After "delete all, insert all" they do not.

## Limitations

- The key must identify a child within its parent. Two stored rows with the same key are treated as
  one; protect the pair with a unique index.
- A unique index over the parent and the position fails when two rows swap places, because SQLite
  checks each row at once. Leave that index non-unique.
- Keys are matched in Python: `1` and `"1"` differ, and collations do not count.
- A value that the column converts, such as `"5"` for an `INTEGER`, looks changed each time. It is
  written again, which is harmless.
- `ValueError` for a bad list or name, `sqlite3.Error` for refused values; nothing is written then.
- Two callers at once: the second waits for the first, up to the connection's `timeout`.
- Other databases: the same steps work. Lock the parent row first (`SELECT ... FOR UPDATE`), since
  there two transactions can read the old list at the same time.

## Tests

`tests/database/diff_write` runs random sequences of lists against full replacement and compares
the tables, with and without positions; counts the written rows; checks that other parents, ids and
unnamed columns stay, that value types are kept, and that errors change nothing.
