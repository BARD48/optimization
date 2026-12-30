# Room check

`reliability.room_check`

## Problem

A backup, an export or an index build runs for a long time and then fails, because the disk is full. On
the way it has taken the space from the database and the logs on the same disk, which fail as well.

## When to use it

- A job writes a lot, and its size is known from the last run or can be estimated.
- Other things on the same disk must go on working.

## Approach

Estimate the need from the size of the last result with a margin for growth, and add a floor that
has to stay free. Compare this with the free space of the disk that will be written to, before the
job starts.

## Baseline implementation

[baseline.py](baseline.py) starts writing and deletes the unfinished file when the disk is full.

## Optimized implementation

[optimized.py](optimized.py):

1. Links in the path are followed, and the nearest folder that exists is taken. So the right disk is
   asked, although the target may not exist yet.
2. Needed is `last_size * factor + floor`. Without a last size only the floor counts.
3. If less is free, `NotEnoughSpace` is raised with both numbers. It is an `OSError` with the code
   for a full disk, so code that handles a full disk handles this too.

## Usage

```python
import tempfile
from pathlib import Path
from velopt.reliability import NotEnoughSpace, require_space

target = Path(tempfile.gettempdir()) / "backups" / "today.tar"
try:
    room = require_space(target, last_size=5_000_000, factor=1.2, floor=1_000_000)
except NotEnoughSpace as error:
    print("not started:", error)
else:
    print("start the backup;", room.needed, "bytes needed")
```

Run the example with `velopt demo reliability.room_check`.

## Benchmark

```bash
velopt bench reliability.room_check --quick
```

Some jobs fit on a pretended disk and some do not. Both variants must finish and refuse the same
jobs. `mib_written_for_nothing` is what the refused jobs had written until they failed.

## Time complexity

O(d) for a path of depth d; one question to the file system. The baseline writes until the disk is
full.

## Space complexity

O(1).

## Trade-offs

- **An estimate can be wrong in both directions.** A job that shrank may be refused although it would
  have fitted; one that grew by more than the factor fails half-way all the same. Keep handling a
  full disk in the job.
- For small files it is not worth a line. Just write.

## Limitations

- Nothing is reserved. Two jobs that ask at the same moment may both be told that there is room. Let
  jobs that write to one disk run one after the other, or give them a common budget in bytes as in
  `reliability.memory_admission`.
- The free space reported by the system may not include quotas of a user, a container or a network
  file system.
- On POSIX systems the space reserved for the administrator does not count as free.
- `NotEnoughSpace` if there is too little, `FileNotFoundError` for a drive that does not exist,
  `ValueError` for negative sizes. No state, so it is safe for threads. The question can block for a
  while on a network drive; in a coroutine use `asyncio.to_thread`.

## Tests

`tests/reliability/room_check` replaces the question to the system and checks the arithmetic at the
limit, paths that do not exist yet, links to another place, missing drives, the error's code and
numbers, and one call that asks the real disk.
