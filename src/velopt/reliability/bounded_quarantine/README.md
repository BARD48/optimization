# Bounded quarantine

`reliability.bounded_quarantine`

## Problem

An output fails its check: a picture is damaged, a file cannot be parsed. If it is deleted, nobody
can find out why. If it is kept, and so are all the others, a bad day fills the disk and takes down
everything that writes to it.

## When to use it

- Failed files help to find the cause, and somebody looks at them now and then.
- A series of failures must not use more than a fixed amount of disk space.

## Approach

Move the file into a folder with three limits: number of files, bytes and age. Make room first, by
deleting the oldest, and only then move the new one in. The names carry the time of arrival, so the
order is known after a restart without an index.

## Baseline implementation

[baseline.py](baseline.py) moves every failed file into a folder and leaves the rest to somebody.

## Optimized implementation

[optimized.py](optimized.py):

1. `keep` refuses links, folders and devices, and a file that is larger than the whole limit.
2. It lists the folder and deletes from the oldest on until the new file fits. The limits are kept
   at every moment, so also after a crash. A new `Quarantine` applies them once at its start.
3. The move is one rename to a name made of the time, a random part and the old name. Across file
   systems the file is copied under a second name, written through to the disk, and then renamed.
4. A file that was changed recently, other than by its arrival, is taken to be in use. It counts,
   but it is not deleted. If such files take up all the room, the new one is not kept.
5. Leftovers of a copy that was killed are deleted as soon as they have not changed for `settle`
   seconds.

Links in the folder are deleted as links, and folders in it are never entered.

## Usage

```python
import tempfile
from pathlib import Path
from velopt.reliability import Quarantine

with tempfile.TemporaryDirectory() as root:
    quarantine = Quarantine(Path(root) / "failed", max_files=50, max_bytes=20_000_000)
    output = Path(root) / "page.png"
    output.write_bytes(b"not a picture")
    if not output.read_bytes().startswith(b"\x89PNG"):
        place = quarantine.keep(output)
        if place is None:
            output.unlink()  # too large to keep
    print([path.name.split("-", 2)[2] for path in quarantine.kept()], output.exists())
```

Run the example with `velopt demo reliability.bounded_quarantine`.

## Benchmark

```bash
velopt bench reliability.bounded_quarantine --quick
```

A series of outputs fails. Both variants must still hold the latest ones, byte for byte. The figures
to look at are `files_left` and `bytes_left`.

## Time complexity

O(n log n) per `keep` for n files in the folder, which `max_files` bounds. A copy across file
systems is O(bytes).

## Space complexity

At most `max_files` files and `max_bytes` bytes, apart from files that others are writing.

## Trade-offs

- Listing the folder for every failure costs more than a plain move. With a few hundred files that
  does not matter; for many thousands use folders per day.
- Evidence is lost when the limit is reached. A burst of equal failures can push out the one that
  differed; use one quarantine per kind of failure if that matters.
- If a failed file can be made again from its input, keep a note about the input instead.

## Limitations

- The folder must be used for nothing else. Foreign files in it count and are deleted in their turn.
- `keep` returns `None` and leaves the file alone if it cannot fit. Decide then what to do with it.
- `ValueError` for anything but a regular file, `OSError` if it cannot be moved. On Windows, a file
  that is open elsewhere usually cannot be moved or deleted.
- After a crash in the middle of a move across file systems the file can exist in both places.
- Several processes can share a folder. If they add files at the same moment, the limits can be
  exceeded by these files until the next call.
- The order follows the wall clock. Thread-safe; the calls block on the disk.
- Failed files can hold private data. Give the folder the same protection as their source.

## Tests

`tests/reliability/bounded_quarantine` checks the limits after every single move, interrupts moves,
simulates another file system, full disks and files in use, plants links, and lets threads share
one folder.
