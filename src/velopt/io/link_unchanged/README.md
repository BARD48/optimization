# Link what stays unchanged

`io.link_unchanged`

## Problem

Ten variants of a project folder are needed: ten settings, ten experiments, ten builds. Each
contains the same large models, archives or data files. Copying the folder ten times writes those
files ten times, although only a small file differs.

## When to use it

- Most of the bytes are in files that no variant changes.
- The variants lie on the same volume as the source.
- You know which files will be edited, and which program edits them.

## Approach

Give the big files a second name instead of a second copy: a hard link. Make real copies only of
the files that will be edited.

## Baseline implementation

[baseline.py](baseline.py) copies the whole folder with `shutil.copytree`.

## Optimized implementation

[optimized.py](optimized.py):

1. Looks through the source and refuses what it cannot clone, before anything is made.
2. Copies the files and folders named in `edited`. A name that does not exist is an error: a
   misspelled one would otherwise be linked, and editing it would change the source.
3. Makes a hard link for every other file, and copies the file if the system refuses the link.
4. Makes symbolic links again as they are, without following them.
5. Removes the target if anything fails.

`replace_file(path, data)` changes a linked file safely: it writes a new file next to it and puts
that in its place. The other names keep the old content.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.io import clone_tree, replace_file

with tempfile.TemporaryDirectory() as folder:
    source, variant = Path(folder, "source"), Path(folder, "variant")
    source.mkdir()
    (source / "model.bin").write_bytes(bytes(1_000_000))
    (source / "settings.json").write_text('{"rate": 1}')

    report = clone_tree(source, variant, edited=["settings.json"])
    (variant / "settings.json").write_text('{"rate": 2}')  # a copy: edit it as you like
    replace_file(variant / "model.bin", b"smaller")  # a link: replace it, never write into it
    print(report)
    print((source / "settings.json").read_text(), (source / "model.bin").stat().st_size)
```

| Field of the report | Meaning |
|---|---|
| `linked`, `linked_bytes` | files that are shared with the source |
| `copied`, `copied_bytes` | files that were written |
| `refused_links` | files among the copied ones that could not be linked |

## Benchmark

```bash
velopt bench io.link_unchanged --quick
```

A run clones a folder with large files, changes the settings in the clone and deletes it again.
The two clones are compared byte by byte. `bytes_written` counts what was really copied.

## Time complexity

O(number of files + bytes of the edited files). The baseline takes O(all bytes).

## Space complexity

On disk, the edited files and one directory entry for each linked file.

## Trade-offs

- **The rule is the price.** A program that opens a linked file and writes into it changes it in
  the source and in all variants. Many editors and tools replace files, but not all. When in
  doubt, name the file in `edited`.
- For folders of small files the gain is small, because making a link costs about as much as
  copying a few kilobytes.
- File systems with cheap copies (copy on write) give the same saving without the rule. Use their
  own copy command where you have one.
- Permissions and times belong to the file, so a change of them is shared as well.

## Limitations

- Hard links work within one volume. Elsewhere, and on file systems without them, all files are
  copied; `refused_links` tells you.
- A backup or an archive program may store a linked file once for each name.
- `CloneError` before anything is made: a name in `edited` that is not in the source, a target
  inside of the source, a junction, a socket or a device.
- `FileExistsError` if the target exists, other `OSError`s as they come; the incomplete target is
  removed. Making symbolic links needs a privilege on Windows.
- `replace_file` does not wait until the data is on the disk, and it fails on Windows while another
  program has the file open or if it is read-only.
- The source must not change during the clone. Synchronous; use a thread from asyncio code.

## Tests

`tests/io/link_unchanged` covers random folders, which files are shared, edits on either side,
refused links, symbolic links, misspelled names, failures in the middle, and `replace_file`.
