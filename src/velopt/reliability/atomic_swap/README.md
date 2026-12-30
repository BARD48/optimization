# Atomic swap

`reliability.atomic_swap`

## Problem

An index, a model or a configuration is rebuilt in the place where it is read. During the rebuild,
readers find half of it. If the rebuild fails or the process is killed, the old version is already
gone, and the new one never comes.

## When to use it

- A file or folder is read by others while it is replaced now and then as a whole.
- A rebuild can fail, and the previous version is better than none.

## Approach

Build the new version under another name in the same folder. Check it. Bring it to the disk. Then
rename it into place. Up to the rename nothing has happened to the old version.

## Baseline implementation

[baseline.py](baseline.py) deletes the old version and builds the new one at its place.

## Optimized implementation

[optimized.py](optimized.py):

1. The new version gets a random name of a fixed form beside the target, so that the rename stays on
   one file system.
2. `verify` can refuse it. On any error it is deleted, and the target was never touched.
3. The content is flushed before the rename. Otherwise a power failure could leave the new name with
   an empty file behind it.
4. A file is replaced by one `os.replace`. A folder needs two renames: old out of the way, new into
   place. If the second one fails, the first is undone.
5. If the process dies between the two renames, both versions are there under names that belong
   together. `recover_swap` moves the new one, which was verified, into place. `build_and_swap` does
   this at its start as well.
6. Left-overs of killed builds are deleted when they are old enough, and only if their name has the
   exact form this module uses for this target.

## Usage

```python
import tempfile
from pathlib import Path
from velopt.reliability import build_and_swap, recover_swap

with tempfile.TemporaryDirectory() as folder:
    target = Path(folder) / "prices.csv"
    recover_swap(target)  # once at the start of the service; matters for folders

    def build(path):
        path.write_text("bolt,3\nnut,1\n")

    build_and_swap(target, build, verify=lambda path: path.stat().st_size > 0)
    print(target.read_text().splitlines(), [path.name for path in Path(folder).iterdir()])
```

Run the example with `velopt demo reliability.atomic_swap`.

## Benchmark

```bash
velopt bench reliability.atomic_swap --quick
```

A folder is built, rebuilt, and then a third build fails halfway. The content after the successful
rebuild must be equal. The figure to look at is `good_files_after_a_failed_rebuild`.

## Time complexity

That of the build, plus one flush per file and at most two renames.

## Space complexity

Both versions exist at the same time, so twice the space is needed on that disk.

## Trade-offs

- **It is slower than writing in place**, because every file is flushed to the disk. For a folder of
  very many small files this dominates; pack them into one file.
- For something that is cheap to rebuild and has no readers during the rebuild, write in place.
- Rebuilding everything for a small change is wasteful. A database handles small changes better.

## Limitations

- **For a folder there is a moment between the two renames in which it is missing.** Readers should
  try again once. If that is not possible, pack the folder into one file, or let readers find the
  current version through a small file that you replace with this function.
- A reader that opens several files of a folder one after the other can get some from the old and
  some from the new version.
- One build of a folder at a time. For a file, several builds may run at once and the last one wins.
- `orphan_age` must be longer than the longest build, or a build that is still running loses its
  work.
- Windows does not rename what somebody has open. The rename is then tried for about a second; after
  that `PermissionError` is raised, and the old version stays.
- `NotVerified` if `verify` returns `False`, `FileNotFoundError` if `build` makes nothing,
  `ValueError` if a file would become a folder or the other way round. All else comes from `build`,
  `verify` or the file system.
- It blocks; in a coroutine use `asyncio.to_thread`. Permissions are taken over from the old version,
  owner and extended attributes are not.

## Tests

`tests/reliability/atomic_swap` stops the function before each of its steps, for files and for
folders, and checks that the old or the new version is there as a whole, also after a real process
is killed between the two renames. It covers refusal, failing builds, links, permissions, readers
that read all the time, and that only its own left-overs are deleted.
