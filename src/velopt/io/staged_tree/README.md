# Bring a tree of small files over in one stream

`io.staged_tree`

## Problem

A tool opens thousands of small files through a shared, virtual or remote file system. Every open
and every stat costs a round trip, so the time goes into overhead for each file and not into
reading or working.

## When to use it

- The tool reads most of many small files, such as an analyser, a compiler or a search.
- The side that has the files can run a little code that walks and packs them.
- A snapshot is good enough while the tool runs.

## Approach

The side that has the files packs only what matters into one sequential stream: dependencies,
build output and bulk data are left out by rule. The side that works unpacks it into a temporary
folder on its own fast storage, runs the tool there and removes the folder. Where access is
already local, the tree is used in place.

## Baseline implementation

[baseline.py](baseline.py) walks the tree through the boundary: one call for each folder, one for
each file.

## Optimized implementation

[optimized.py](optimized.py):

- `pack_tree(root)` yields byte chunks: a tar archive whose last member states the number of
  files and bytes, the caller's `revision`, and what was left out, by rule, with count and bytes.
- `unpack_tree(chunks)` writes the files itself, so the same checks hold on every Python version:
  only plain files and folders with plain relative names, no name twice, limits on content and
  count. It does not use `extractall` or its filters. The block runs only with a complete tree.
- `tree_for(local, fetch)` uses a local tree in place and stages one otherwise.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.io import pack_tree, unpack_tree

with tempfile.TemporaryDirectory() as there:
    (Path(there) / "a.txt").write_text("hello")
    with unpack_tree(pack_tree(there, revision="r1")) as tree:
        print(tree.revision, tree.files, (tree.root / "a.txt").read_text())
```

In real use `pack_tree` runs where the files are, and its chunks travel over a connection, a pipe
or a command's output.

## Benchmark

```bash
velopt bench io.staged_tree --quick
```

A local server that answers one request for each folder or file stands for the slow boundary. The
tool must see the same content both ways. Compare round trips and bytes. `few-large-files` saves
next to nothing, and `two-of-many` sends the whole tree for two files. The times come from one
machine, where a round trip is nearly free; they do not tell what a real remote system gains.

## Time complexity

O(files + bytes) on both sides. The boundary is crossed once instead of once for each file.

## Space complexity

A full copy of the selected files in the temporary folder. In memory, about one chunk on each
side, and one record for each member while it is unpacked.

## Trade-offs

- Everything selected is sent, read or not. A tool that reads two files should ask for two files.
- The archive adds a header of at least 512 bytes to each file and pads it to a multiple of 512.
  For tiny files that is more than the files themselves, and more bytes travel than one request
  for each file would take. If bytes matter, compress the chunks on the way and decompress them
  before `unpack_tree`; headers and padding shrink well.
- With a few large files there are few round trips to save, and the copy costs time and space.
- The copy is written to disk. If that is slow, give a memory-backed folder as `parent`.

## Limitations

- **A snapshot, not a view.** Later changes are not seen. It is not atomic either: files are read
  one after another. A file that changes size while it is read is an error; a change that keeps
  the size is not noticed. Pass a `revision` or a digest, and check it if it matters.
- **Read `left_out`.** `build/`, `dist/` and `target/` are excluded by default and are source
  folders in some projects. Patterns match single names, not paths.
- Names that do not mean the same everywhere (such as `a:b`, `con.txt` or a trailing dot) are
  left out and counted. Two names that differ only in case fail on a system that ignores case;
  two such folders are merged there.
- Links are never created. Owners, permissions beyond "executable" and attributes are dropped.
- The folder is removed with all that the tool wrote into it. Put results elsewhere.
- The limits bound what one stream can take; they do not bound many streams at once. The end
  record is not a signature: take the stream only from a sender you trust for the content.
- Both functions block. In async code run them in a thread.
- Nearby: `io.build_context` lists what a build would send; `io.link_unchanged` makes variants on
  one volume; `documents.archive_guard` unpacks ZIP files from strangers; `io.streamed_archive`
  packs a download on the way.

## Tests

`tests/io/staged_tree` compares trees before and after, checks the counts of what is left out,
cuts a stream at many places, builds hostile archives (absolute names, `..`, links, devices,
double names, too much data), and checks that the folder is gone after every kind of end. A local
server counts the round trips.
