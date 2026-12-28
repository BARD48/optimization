# Lazy bodies

`memory.lazy_bodies`

## Problem

A page lists reports, templates or messages with name, size and date. The program behind it has
loaded every one of them in full, because the collection is a dictionary of complete items.

## When to use it

- Listings are frequent, opening an item is rare, and the bodies are much larger than their
  metadata.
- The bodies are files that seldom change while the index is in use.

## Approach

Keep an index with the metadata only. Read a body when it is opened, keep the last few within a
limit in bytes, and check that the file is still the one that was indexed.

## Baseline implementation

[baseline.py](baseline.py) reads every file into a dictionary.

## Optimized implementation

[optimized.py](optimized.py), `LazyBodies`:

1. Collects name, size and modification time of the matching files. Listing opens none of them.
2. `read(name)` returns the kept body or reads the file, then compares size and time with the index.
   A difference raises `BodyChanged`; a listing and a body of two versions are never mixed silently.
3. The bodies used last stay in memory up to `max_cached_bytes`. The one not used for longest goes
   first, and a body above the limit is never kept.
4. Only indexed names are read. A name such as `../secret` is a `KeyError`.

## Usage

```python
import tempfile
from pathlib import Path
from velopt.memory import LazyBodies

with tempfile.TemporaryDirectory() as folder:
    Path(folder, "a.txt").write_text("first report")
    Path(folder, "b.txt").write_text("second report")
    reports = LazyBodies(folder, "*.txt", max_cached_bytes=1 << 20)
    print([(info.name, info.size) for info in reports])
    print(reports.read("b.txt"))
```

`pattern` is a `glob` pattern; `"**/*.txt"` includes subfolders, with names like `"2024/a.txt"`.

Run the example with `velopt demo memory.lazy_bodies`.

## Benchmark

```bash
velopt bench memory.lazy_bodies --quick
```

A folder of generated files is listed and three files are opened. Listing and checksums are
compared, and `held_bytes` is what the collection keeps in memory.

## Time complexity

O(files) for the index, O(size) for reading a body, O(1) plus one look at the file's metadata for a
body that is kept.

## Space complexity

One small record for each file, plus at most `max_cached_bytes`.

## Trade-offs

- If nearly every body is opened anyway, reading them on demand saves nothing.
- Opening a body can now fail or take time in the middle of the work: the file may be gone, or on a
  slow network drive.
- For bodies too large to hold even one at a time, open the file and stream it instead.

## Limitations

- The index is a snapshot. New files do not appear, and after `BodyChanged` you make a new
  `LazyBodies`.
- A change is recognised by size and modification time. A change that keeps both, within the
  resolution of the file system's clock or by setting the time back, goes unnoticed. If that
  matters, keep a digest of each body.
- `KeyError` for an unknown name, `BodyChanged` (a `RuntimeError`) for a changed or removed file,
  `OSError` for a file that cannot be read.
- Symbolic links in the folder are followed.
- Safe between threads. Two threads that open the same body at once may both read the file. Reading
  blocks, so use a thread in async code.

## Tests

`tests/memory/lazy_bodies` counts opened files to show that listing opens none, and covers the limit
of the kept bodies, changed, removed and growing files, subfolders, unknown names and threads.
