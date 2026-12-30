# Spill to disk

`memory.spill_to_disk`

## Problem

An upload, a download or an export is collected before it is used, and nobody knows its size in
advance. Collected in memory, one large item can take the whole process down. Collected in a file,
every tiny item costs file operations.

## When to use it

- Most items are small, and a few are very large.
- The consumer needs a file it can seek in, such as an archive reader or a retried upload.

## Approach

Keep the data in memory up to a threshold. When it grows beyond, move it to a temporary file and go
on there. Refuse to grow above a hard maximum.

## Baseline implementation

[baseline.py](baseline.py) collects everything in `io.BytesIO`.

## Optimized implementation

[optimized.py](optimized.py), `SpillBuffer`:

1. It is a normal binary file object: `write`, `read`, `readline`, `readinto`, `seek`, `tell`,
   iteration, `with`.
2. The write that would exceed `threshold` first moves the content to a temporary file. This
   happens once, and the position is kept.
3. A write that would exceed `maximum` raises `SpillLimit` and writes nothing.
4. Closing removes the file, on an error too when `with` is used.

The standard library's `tempfile.SpooledTemporaryFile` has the threshold as well, but no maximum,
and it moves to disk only after the large write has already been stored in memory.

## Usage

```python
import shutil, io
from velopt.memory import SpillBuffer, SpillLimit

upload = io.BytesIO(b"x" * 50_000)
with SpillBuffer(threshold=10_000, maximum=1_000_000) as body:
    shutil.copyfileobj(upload, body)
    body.seek(0)
    print(body.on_disk, len(body.read()))
```

| Argument | Meaning |
|---|---|
| `threshold` | bytes kept in memory; default 1 MiB; 0 means: always on disk |
| `maximum` | hard limit of the content; default 1 GiB |
| `folder` | where the temporary file goes; default: the system's folder |

Run the example with `velopt demo memory.spill_to_disk`.

## Benchmark

```bash
velopt bench memory.spill_to_disk --quick
```

A stream is collected and read back; size and checksum are compared. Look at the Python peak: it
follows the content in one variant and the threshold in the other. The time is not the point.

## Time complexity

O(bytes). Content above the threshold is written to the disk and read back from it.

## Space complexity

At most `threshold` bytes of content in memory, and up to `maximum` on disk.

## Trade-offs

- Above the threshold the disk and the system's cache set the pace. While the file fits into that
  cache, it need not be slower than a growing buffer in memory; on a busy or slow disk it is.
- If the consumer can work on the stream directly, collect nothing at all. That is better than
  either variant.
- On many systems the temporary folder itself lives in memory (`tmpfs`). Then spilling saves
  nothing: pass a `folder` on a real disk.

## Limitations

- Total memory is `threshold` times the buffers open at the same time. Total disk use is not
  limited over several buffers.
- `SpillLimit` is a `ValueError`. After it, the content written before is still readable.
- A full disk raises `OSError`. If it happens while moving, the content in memory stays usable; if
  it happens in a later write, that write may be stored in part.
- `truncate` and `fileno` are not supported.
- One thread at a time. Writing and reading block, so in async code use a thread for large content.

## Tests

`tests/memory/spill_to_disk` checks sizes around both limits, one single move, the position, random
operations next to `BytesIO`, use by the standard library, failures and the removal of the file.
