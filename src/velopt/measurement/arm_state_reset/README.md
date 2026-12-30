# Fresh state for each arm

`measurement.arm_state_reset`

## Problem

Two versions are measured one after the other on the same database. The first one adds rows, fills
caches and lets the statistics learn. The second one finds a larger table and warm caches. The
difference between the arms is then partly a difference between "first" and "second".

## When to use it

- Arms write data, or learn from it, and later arms can see that.
- The data is a folder or a file, such as an SQLite database, that can be copied in seconds.
- An experiment must leave the original as it was, even when it fails.

## Approach

Take one snapshot. Before each arm put it back, clear the caches, and compare a digest with the
snapshot's. At the end put the original back.

## Baseline implementation

[baseline.py](baseline.py) runs the arms one after the other.

## Optimized implementation

[optimized.py](optimized.py), the context manager `fresh_state`:

1. Copies the folder or file to a temporary place and checks that the copy has the same digest.
2. `restore()` empties the folder, copies the snapshot back, calls the functions in `resets` and
   compares digests again. If they differ, `StateDiffers` is raised and the arm must not run.
3. For a file, SQLite's `-wal` and `-journal` files belong to the state, and `-shm` is removed.
4. When the block ends, normally or by an exception, the original is restored once more.
5. If even that fails, the snapshot is kept and the error says where.

The digest covers names and contents in sorted order, so the order in which a system lists files
does not matter.

## Usage

```python
from pathlib import Path

from velopt.measurement import fresh_state

store = Path("store")
store.mkdir()
(store / "a.txt").write_text("one")
cache = {}

with fresh_state(store, resets=[cache.clear]) as state:
    for arm in ("old", "new"):
        digest = state.restore()
        cache["a"] = (store / "a.txt").read_text()
        (store / f"{arm}.txt").write_text("left behind")
        print(arm, digest[:8], sorted(file.name for file in store.iterdir()))

print("afterwards:", sorted(file.name for file in store.iterdir()), cache)
```

## Benchmark

```bash
velopt bench measurement.arm_state_reset --quick
```

Equal arms that add rows to a database and read all of it. The first arm must be the same in both
variants; the last arm shows what the arms before it left behind.

## Time complexity

O(bytes) for the snapshot, and for each arm one copy and one digest.

## Space complexity

One copy of the data on disk.

## Trade-offs

- For large data the copies take longer than the arms. Snapshots of the file system or a template
  database do the same faster.
- Data that was just copied lies in the system's file cache. All arms are equal in that, but none
  of them is cold.
- An arm that starts fresh never shows the effects of growth. Those need a long run of one arm.

## Limitations

- **Nothing may have the data open** while it is copied or restored: close connections before
  `restore()` and before the block ends. On Windows open files make it fail with
  `PermissionError`; elsewhere a program may go on with deleted files.
- If the process is killed, the original is not put back. The snapshot stays in the system's
  temporary folder, in a folder called `arm-state-...`.
- Times and contents are copied, owners and special files are not. Links are kept as links.
- State elsewhere, such as in another server or in statistics, needs a function in `resets`.
- The path must exist; `FileNotFoundError` otherwise. One thread at a time.

## Tests

`tests/measurement/arm_state_reset` covers folders, single files and SQLite with a write-ahead log,
added, changed and deleted files, resets, digests, errors in the block and a restore that fails.
