# Mark what a reader could see

`database.commit_visibility_mark`

## Problem

Something was computed from a table: a cache, a search index, a copy. Later the question is which
rows have changed since. The usual answer, a number or a time in every row, has a hole. A row gets
its number when it is written, and becomes visible when its transaction commits. If a slow writer
takes 998 and commits after 1000 was seen, nobody ever looks at 998 again. It happens rarely, leaves
no error, and the copy stays wrong.

## When to use it

- Results are kept up to date by asking for changed rows, and several writers overlap.
- A change that is missed matters.

## Approach

Remember the snapshot itself: PostgreSQL can tell which transactions a statement could see, as a
short text. Every row carries the number of the transaction that wrote it. Later, all rows whose
transaction was not visible in the remembered snapshot count as changed, in whatever order they were
committed.

## Baseline implementation

[baseline.py](baseline.py) numbers every write from a sequence, and asks for rows above the highest
number that was seen. A time of change behaves the same, with a coarser number.

## Optimized implementation

[optimized.py](optimized.py):

1. `track_changes` adds a column of type `xid8` and a trigger that fills it at every write. This
   type has 64 bits and never starts again, unlike the 32 bits of the hidden `xmin`. Adding it does
   not rewrite the table.
2. `VisibilityMark.take` stores `pg_current_snapshot()`, before anything is read.
3. `changed` returns the rows that `pg_visible_in_snapshot` denies. A second condition on the lowest
   open transaction of the mark lets an index skip everything older.
4. The mark also knows the history of the server. After a restore from a backup, or a change of the
   primary, numbers can be given out a second time, and the mark is refused.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import VisibilityMark, track_changes

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    connection.execute("CREATE TEMP TABLE item (id integer, name text)")
    track_changes(connection, "pg_temp.item")

    mark = VisibilityMark.take(connection)  # first the mark
    copy = dict(connection.execute("SELECT id, name FROM item").fetchall())  # then the read

    connection.execute("INSERT INTO item VALUES (1, 'new')")

    following = VisibilityMark.take(connection)  # the next mark, before looking
    copy.update(mark.changed(connection, "pg_temp.item", ["id", "name"]))
    mark = following
    print(copy)
```

## Benchmark

```bash
velopt bench database.commit_visibility_mark --quick
```

Four writers change rows in transactions that overlap, and a reader keeps a copy by asking for
changes. `rows_missed` counts wrong rows in the copy at the end. The time is not the point. It needs
a server and is skipped without one.

## Time complexity

With an index on the column, O(log rows + rows written since the oldest transaction that was open
at the mark). Without one, the table is read.

## Space complexity

Eight bytes per row, and the index if you make one. A mark takes about 20 bytes, plus 20 for each
transaction that was open.

## Trade-offs

- An index on the column makes every update write to the indexes, also when no other indexed column
  changed. For a small table, leave it out.
- Only one writer at a time, or writers that take a lock in the order of their numbers: then a plain
  number is right and cheaper.
- Changes between the mark and the reading are reported twice. The work with a changed row must not
  mind that.
- Logical decoding delivers every change in the order of the commits, deletes included. It needs a
  replication slot, a consumer that never stays away for long, and more rights.

## Limitations

- **Deleted rows are not reported.** Mark rows as deleted instead, or write their keys to a second
  table with the same column.
- A transaction's own writes count as changed for a mark that it took itself. Take marks outside of
  transactions that write to the table.
- Marks are taken on the primary only.
- The number of a transaction is that of its outermost level; savepoints make no difference.
- `COPY` and `INSERT` fire the trigger. Replication and `session_replication_role = replica` do not.
- Adding the column needs a short exclusive lock on the table, and the right to create a function in
  its schema.
- `MarkUnusable` (a `RuntimeError`) on a standby and after a restore. Then compute everything anew.

## Tests

`tests/database/commit_visibility_mark` has a writer that starts first and commits last, which the
baseline misses; follows a table through random overlapping transactions with savepoints and
rollbacks and compares the copy; checks own writes, marks taken in every isolation level, use of the
index, that no transaction stays open, and that marks of another history are refused.
