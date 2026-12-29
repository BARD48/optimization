# Restore rehearsal

`reliability.restore_rehearsal`

## Problem

The nightly backup ends with exit code 0 and a file of the usual size. Nobody has ever restored it.
On the day it is needed, half of the uploaded files are missing, the database was copied in the
middle of a write, or the restore needs a step that nobody wrote down.

## When to use it

- You make backups and could not say today that one of them works.
- After each change of the backup or of the restore procedure, and on a schedule in between.

## Approach

A backup is good when it has been restored. While it is written, note what the original holds. Then
restore it into a place that is thrown away, and compare row by row and file by file.

## Baseline implementation

[baseline.py](baseline.py) looks whether the backup is finished and not empty.

## Optimized implementation

[optimized.py](optimized.py):

1. `write_backup()` reads the numbers for the manifest and makes the copy in one read transaction,
   so both belong to the same moment, even while others write. The numbers come from the original,
   not from the copy: a mistake in copying shows.
2. The manifest has the number and a digest of the rows of each table, a digest of the schema, and
   size and digest of each file that a row names. It is written last.
3. `rehearse_restore(backup, restore)` calls your restore procedure with a temporary folder as its
   target. Without one, `restore_backup()` copies.
4. The restored database has to pass SQLite's own check and to agree with the manifest. The digest
   of a table does not depend on the order of its rows.
5. The result has a list of `problems` in words, and `ok` if there is none.
6. The temporary folder is removed in any case. The backup is never opened as a database, because
   that alone can change files; if your procedure changes the backup, this is a problem too.

## Usage

```python
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from velopt.reliability import rehearse_restore, write_backup

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    (root / "uploads").mkdir()
    (root / "uploads" / "plan.txt").write_text("the plan")
    with closing(sqlite3.connect(root / "app.sqlite")) as db, db:
        db.execute("CREATE TABLE document (title TEXT, file TEXT)")
        db.execute("INSERT INTO document VALUES ('Plan', 'plan.txt')")

    write_backup(
        root / "app.sqlite",
        root / "uploads",
        root / "backup",
        names="SELECT file FROM document",
    )
    result = rehearse_restore(root / "backup")
    print(result.ok, result.rows, "rows,", result.files, "file")

    (root / "backup" / "files" / "plan.txt").write_text("the pla")
    for problem in rehearse_restore(root / "backup").problems:
        print(problem)
```

## Benchmark

```bash
velopt bench reliability.restore_rehearsal --quick
```

One good backup and several with one damage each. The rehearsal takes longer, as it reads
everything; compare how much of the damage is noticed.

## Time complexity

Writing and rehearsing read each row and each byte of the files a fixed number of times.

## Space complexity

A rehearsal needs free space for one whole restored copy. In memory there are one row, one block of
a file, and the names of the files.

## Trade-offs

- A rehearsal costs as much reading and writing as a real restore. Run it on another machine or at a
  quiet time.
- While the backup reads the database, a writer without WAL mode has to wait, and with it the log
  grows.
- For data that can be made again from its sources, a check of the size may be enough.

## Limitations

- It proves that the backup equals the original at that time, not that the original was right.
- Files must not be changed or deleted between the snapshot and their copy. A deleted one ends the
  backup with `FileNotFoundError`; run it again.
- It does not show how old the newest backup is. Watch that separately, for example with
  `reliability.dead_man_switch`.
- The rehearsal has to find all keys and passwords that a real restore needs. Run it where the
  original is out of reach to be sure that nothing depends on it.
- For SQLite. The manifest and the comparison work the same way for other databases, with a dump
  that is tied to a snapshot.
- Several rehearsals of one backup can run at the same time.
- A server database also has owners, grants, row rules, roles, default rights and settings. Compare
  them as well: rows alone can match while nobody, or everybody, can read them. If the source went
  on changing and the numbers do not come from the backup's own snapshot, compare only what was
  written before the moment of the backup.

## Tests

`tests/reliability/restore_rehearsal` plants each kind of damage, cuts the database at several
lengths, writes to the original at every step of the backup, uses restore procedures that fail,
forget something or are interrupted, and checks that no temporary folder is left and that neither
the original nor the backup is touched.
