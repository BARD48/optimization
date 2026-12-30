# Restore that keeps deletions

`reliability.restore_keeps_deletions`

## Problem

The database is lost and last week's backup is restored. With it come back all the items that were
deleted since: accounts that were closed, documents that people asked to have removed, files that
nobody should see any more. The backup cannot know better.

## When to use it

- Deleted has to mean deleted, by promise or by law.
- You restore single tables or whole databases from backups that are older than the last deletion.

## Approach

Write down every deletion, in a place that is not lost together with the database. When a backup is
restored, read these records first, leave out what they name, and all that depended on it. Without
the records, do not restore.

## Baseline implementation

[baseline.py](baseline.py) adds every row and file that is missing.

## Optimized implementation

[optimized.py](optimized.py):

1. `note_deletion()` writes a record of table, key and time. One record for the top item is enough;
   dependent rows are found by their `parents`.
2. `restore_without()` stops with `DeletionsUnknown` if the records cannot be read, or if they end
   earlier than those in the backup, because then a part has been lost.
3. It collects the keys of all rows that must not exist, from the records and then along the parents
   until there are no more.
4. In one transaction it removes such rows from the target, adds the missing rows of the backup, and
   writes the records into the target. Rows that the target has stay as they are.
5. Files are copied before the transaction ends, so no row without its file is ever seen. Files that
   only deleted rows named are removed after it.
6. A second run finds nothing to do. After an interruption, it finishes the work.

## Usage

```python
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from velopt.reliability import RestoreTable, create_deletions, note_deletion, restore_without

SCHEMA = """
CREATE TABLE customer (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE invoice (id INTEGER PRIMARY KEY, customer_id INTEGER, amount INTEGER);
"""

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    with closing(sqlite3.connect(root / "backup.sqlite")) as db, db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO customer VALUES (1, 'Ada'), (2, 'Bo')")
        db.execute("INSERT INTO invoice VALUES (10, 1, 5), (11, 2, 7)")
    with closing(sqlite3.connect(root / "deletions.sqlite")) as db, db:
        create_deletions(db)
        note_deletion(db, "customer", 2, datetime.now(UTC))
    with closing(sqlite3.connect(root / "new.sqlite")) as db:
        db.executescript(SCHEMA)

    result = restore_without(
        root / "new.sqlite",
        root / "backup.sqlite",
        root / "deletions.sqlite",
        [
            RestoreTable("customer"),
            RestoreTable("invoice", parents={"customer_id": "customer"}),
        ],
    )
    print("added:", result.rows, "left out:", result.left_out)
```

## Benchmark

```bash
velopt bench reliability.restore_keeps_deletions --quick
```

A database is restored into an empty one after every tenth document was deleted. Compare how many
deleted rows and files come back.

## Time complexity

`O(n log n)` for `n` rows in the backup, and one pass over the parents for each level of
dependency. Give the parent columns an index in the backup, as SQLite otherwise builds one for each
pass.

## Space complexity

A copy of the restored rows in the journal of the transaction, the records, and the keys that are
gone.

## Trade-offs

- Each deletion costs one more write, and a second place that has to be kept safe. If that write
  fails, the deletion must fail too, or be tried again.
- Records may be dropped when the last backup from before the deletion is gone, oldest first.
- For data that nobody ever deletes, an ordinary restore is enough.

## Limitations

- Keep keys and times in the records, no contents: the records outlive what was deleted.
- Keys must not be used again for new items. `INTEGER PRIMARY KEY` alone may do that after the last
  row was deleted; `AUTOINCREMENT` does not.
- Dependencies are followed only as declared. If the schema has a foreign key that you forgot,
  `sqlite3.IntegrityError` ends the restore and nothing has changed.
- Triggers of the target run for the restored rows.
- Every table of the backup needs a decision: in `tables` or in `leave_out`. Otherwise `ValueError`.
- Writers wait during the whole transaction. For SQLite files on one machine.
- An error undoes all rows; files that were copied until then stay and are used by the next run.

## Tests

`tests/reliability/restore_keeps_deletions` covers dependent rows over several levels, files, marks,
a second run, a database that is in use, all ways in which the records can be missing, older
schemas, unusual names and random deletions.
