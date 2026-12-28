# Parallel archive members

`io.parallel_members`

## Problem

An export writes many files into a zip archive. The library compresses them one after another in
one thread, so one processor core works and the others wait.

## When to use it

- An archive has several members of considerable size that compress well.
- There are free processor cores, and somebody waits for the archive.

## Approach

Each member of a zip archive is compressed on its own. So workers can compress several at a time,
and one writer puts the finished pieces into the container in the right order.

## Baseline implementation

[baseline.py](baseline.py) writes the archive with `zipfile`, one member at a time.

## Optimized implementation

[optimized.py](optimized.py), `write_archive`:

1. Threads read and compress the members. `zlib` gives up Python's global lock while it works.
2. Each result goes to a buffer in memory. When it grows beyond `buffer`, it moves to a work file
   beside the target.
3. The writer takes the results in order and writes header, compressed bytes and, at the end, the
   directory. It writes the plain zip format, with sizes and checksums in front of each member, so
   every reader can use it.
4. At most two members per worker are taken from `members` ahead of the writer. A generator can
   therefore produce contents one by one.
5. The archive is written under another name and takes the place of the target when it is complete.

## Usage

```python
import zipfile

from velopt.io import write_archive


def members():
    for month in range(1, 13):
        yield f"2024/{month:02}.csv", f"month;value\n{month};1\n".encode() * 1000


write_archive("year.zip", members(), workers=4)
with zipfile.ZipFile("year.zip") as archive:
    print(archive.testzip(), archive.namelist()[:3])
```

| Argument | Meaning |
|---|---|
| `members` | pairs of a name and either `bytes` or the path of a file |
| `workers` | threads; by default one per processor core, at most 8 |
| `level` | zlib level, -1 to 9 |
| `buffer` | compressed bytes a member may hold in memory |
| `stop` | a `threading.Event`; setting it ends the work with `ArchiveCancelled` |

## Benchmark

```bash
velopt bench io.parallel_members --quick
```

Text files of different sizes are written by the library, by one worker and by four. Names, order,
dates, checksums, sizes before and after compression, and contents must be equal.

## Time complexity

The same work as the baseline, divided by the workers as far as cores are free. The largest member
sets the lower limit, because one member is compressed by one worker.

## Space complexity

Up to `2 × workers` members at a time: `buffer` compressed bytes each in memory, the rest in work
files. Contents given as `bytes` are held until they are compressed.

## Trade-offs

- For one large member, or for many tiny ones, it brings nothing.
- Every compressed byte is copied once more, into the container.
- On a server that is busy with other requests, the cores it uses are missing elsewhere. Set
  `workers` accordingly.
- If the receiver should get the first bytes early, stream the archive: `io.streamed_archive`.
- Files that are compressed already are compressed again, as the baseline does it.

## Limitations

- No 64 bit extension: `ArchiveTooLarge` for a member or an archive of 4 GiB and more, and for more
  than 65,534 members. It is raised on the way; the target stays as it was.
- `ValueError` for repeated names and for names that could leave the folder they are unpacked to:
  absolute ones, `..`, backslashes and colons. Folders without files cannot be stored.
- The work files need room beside the target for the compressed members that wait.
- Files are read once, as they are at that moment. Times are local, with a step of two seconds, as
  the format has it. Contents given as `bytes` get the date 1 January 1980.
- The archive is not forced to the disk; after a power failure it may be missing.
- The call blocks. In async code run it in a thread and use `stop`, because cancelling the task does
  not end the thread. Several calls may run at the same time.

## Tests

`tests/io/parallel_members` compares every field with the library's archive, reads archives with a
reader of its own and with another program, and covers order, work side by side, the members taken
ahead, work files, errors, interrupts, stopping, refused names and the limits of the format.
