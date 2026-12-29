# Map a body that is already in a file

`memory.mapped_spool`

## Problem

A framework puts a large request body into a temporary file. The handler reads it back whole,
because a function wants a buffer. Now it is held a second time, in memory that cannot be given
back while the work runs.

## When to use it

- A large body is already in a file, and its consumers take a buffer or a seekable file:
  `hashlib`, `re`, `zlib`, `struct`, `memoryview` slices, `zipfile`.
- Only parts are needed, or the parts are needed one after the other.

## Approach

If the body went to disk, flush it, map the file read-only and hand out the mapping. Its pages
come from the file, are loaded on first use and can be dropped by the system when memory is short.
A small body that is still in memory is used as it is.

## Baseline implementation

[baseline.py](baseline.py) reads the whole file and puts the position back.

## Optimized implementation

[optimized.py](optimized.py), `mapped_body(file)`, a context manager:

- `view` is a read-only `memoryview` of the whole content; `mapped` says where it comes from.
- `reader()` gives a seekable file over the view with its own position, which also works where an
  `mmap` object cannot be given to `zipfile` directly.
- On every path out, the view is released and the mapping closed. The file stays open.

## Usage

```python
import hashlib
import tempfile

from velopt.memory import mapped_body

with tempfile.SpooledTemporaryFile(max_size=1024) as upload:
    upload.write(b"x" * 100_000)
    with mapped_body(upload) as body:
        print(body.mapped, hashlib.sha256(body.view).hexdigest()[:12])
```

## Benchmark

```bash
velopt bench memory.mapped_spool --quick
```

An archive is hashed, searched for a marker and three of its members are read. The results must be
equal. Look at the peak of Python's allocations. `small` stays in memory, so both do the same, and
`needs-bytes` turns the view into `bytes`, so nothing is gained. Mapped pages do not show in that
peak although they can be resident; the difference is that the system may drop them.

## Time complexity

O(1) to map. Reading through the mapping is O(bytes touched), with one page fault for each new
page.

## Space complexity

O(1) of Python allocations beside what the consumer copies. Up to the file size of page cache,
which belongs to the system.

## Trade-offs

- Page faults and the flush cost time; for a small file, `read()` is simpler and as good.
- A consumer that needs true `bytes`, or `find`, `split` and `decode` on the whole, copies it
  after all. `str(view, "utf-8")` decodes without a copy of the bytes, but makes the text.
- Errors of the disk appear while the data is used, not at one `read` call.

## Limitations

- **Truncation.** If another program or thread shortens the file while it is mapped, touching a
  page beyond the new end kills the process on POSIX (`SIGBUS`); no exception can catch it.
  Windows does not shorten a mapped file: the call fails or does nothing. Use this for files
  that only you write.
- **Views must not outlive the block.** A slice kept of a mapped body makes the exit raise
  `BufferError`, and the mapping lives until the slice is dropped. For a body in memory the exit
  succeeds, but the file cannot be written or closed while the slice lives.
- **Deleting.** On POSIX an open, mapped file can be removed and stays readable. On Windows it
  cannot be removed until file and mapping are closed; close the mapping first.
- The whole file is the body, whatever its position. Pipes and sockets are refused, and so are
  text and compressed files. Another wrapper that changes the bytes but has a `fileno` would be
  mapped as it lies on disk.
- On Windows, making a mapping moves the position of the file to 0. The position is put back
  right after; do not use the file from another thread during that moment.
- It looks into `SpooledTemporaryFile._file` to leave a small body in memory; `fileno()` would
  move it to disk.
- To decide where a body goes, see `memory.spill_to_disk`. To let go of a payload early, see
  `memory.drop_input_early`. `indexing.reduced_precision_scan` reads single vectors from a memory
  map that you bring.

## Tests

`tests/memory/mapped_spool` compares the content with `read()` for many sizes around the
threshold, and covers empty files, the position, unflushed writes, held views, errors inside the
block, a closed file, deletion and truncation on the running system, and refused inputs.
