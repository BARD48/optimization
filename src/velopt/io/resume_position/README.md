# Resume reading a file where it stopped

`io.resume_position`

## Problem

A program follows a growing file, such as a log, and passes its lines on. After a restart it
begins at the start and sends everything twice, or at the end and skips what was written
meanwhile. When the file is rotated, a bare number of bytes points into the wrong file.

## When to use it

- Lines are appended to a file, and another program has to receive each of them.
- The reader restarts now and then, or the file is rotated.

## Approach

Save the position after the delivery, in one atomic step, together with what identifies the file:
its number on the disk and a digest of the bytes just before the position.

## Baseline implementation

[baseline.py](baseline.py) keeps the position in memory. After each start it delivers the whole
file again, and the receiver has to drop what it knows.

## Optimized implementation

[optimized.py](optimized.py), `PositionedReader`:

1. `read` opens the file, compares it with what was saved and returns the next complete lines. A
   last line without a line end waits for its rest.
2. `commit` writes the new position to a second file, forces it to the disk and renames it over
   the old one. Call it after the delivery.
3. If the file is another one now, the old one is looked for in the same folder under a name that
   begins with the same name, and read to its end first.
4. If the old file is gone, or the file was cut short or written anew in place, reading starts at
   the beginning and `gap` is true for that call.

This gives **at least once**: a crash between delivery and commit repeats one batch. No order of
these two steps gives exactly once; let the receiver ignore repetitions if they hurt.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.io import PositionedReader

with tempfile.TemporaryDirectory() as folder:
    log, state = Path(folder) / "app.log", Path(folder) / "app.position"
    log.write_bytes(b"one\ntwo\nunfinis")
    reader = PositionedReader(log, state)
    print(reader.read())
    reader.commit()

    reader = PositionedReader(log, state)  # after a restart
    print(reader.read())
    with open(log, "ab") as file:
        file.write(b"hed\n")
    print(reader.read())
```

| Argument | Meaning |
|---|---|
| `path` | the file that grows |
| `state` | file for the position; its folder must exist |
| `max_bytes` | most bytes returned by one `read`, and longest line |

## Benchmark

```bash
velopt bench io.resume_position --quick
```

A log grows in steps, and its reader is started anew after each. The distinct lines received must
be equal; the number of lines delivered is reported.

## Time complexity

O(new bytes) per start instead of O(file).

## Space complexity

O(`max_bytes`) of memory, and one small state file.

## Trade-offs

- Each commit forces a write to the disk. Deliver in batches; a commit for every line is slow.
- A short file that is seldom read is simpler to read whole, if the receiver ignores repetitions.
- If the writer can also send to a queue, that is a better channel than a file.

## Limitations

- At least once, not exactly once.
- Lines can be missed when the file is cut short in place before the last lines were read
  (`copytruncate`), or when it was rotated twice between two reads: only the file that was being
  read is found again, not one that came and went. `gap` tells of the first case, not the second.
- Compressed old files are not read; they count as gone.
- When the new file has content, an unfinished last line of the old one is delivered as it is.
- `LineTooLong` (a `ValueError`) when a line does not fit into `max_bytes`; `ValueError` for a
  state file that cannot be understood, so that nothing is repeated in silence.
- It does not wait for new lines: call `read` again, for example with `io.adaptive_poll`.
- Blocks on the disk. One reader per state file; not safe for threads.

## Tests

`tests/io/resume_position` covers restarts, missing commits, unfinished lines, renaming with and
without an unread rest, cutting short and rewriting in place, lost files, batches, long lines, a
crash while saving, and a random history of writes, rotations and restarts.
