# Copy, hash and limit a stream in one pass

`io.chunked_copy`

## Problem

An upload is read whole into memory to learn its size and digest, and is written to disk after
that. One large upload, or a few at the same time, use up the memory, and the size check comes
after the damage.

## When to use it

- Uploads, downloads or exports of unknown size end in a file.
- You need the digest, the size or a hard limit, and the content itself only on disk.

## Approach

Read fixed blocks. Count each one before it is kept, feed it to the hash and write it. Give the
file its real name only at the end.

## Baseline implementation

[baseline.py](baseline.py) calls `read()` without a size, checks the length, hashes the bytes and
writes them.

## Optimized implementation

[optimized.py](optimized.py):

1. Opens a hidden file with a random name in the target's folder.
2. Reads blocks. The request for the last one is cut so that at most one byte beyond the limit is
   ever read: exactly `limit` bytes pass, `limit + 1` do not.
3. Hashes and writes each block.
4. Renames the file over the target. On any error, also `KeyboardInterrupt`, it removes the file.

## Usage

```python
import io
import tempfile
from pathlib import Path

from velopt.io import StreamTooLarge, copy_stream

with tempfile.TemporaryDirectory() as folder:
    result = copy_stream(io.BytesIO(b"hello"), Path(folder) / "hello.txt", limit=1_000_000)
    print(result.size, result.digest)
    try:
        copy_stream(io.BytesIO(b"hello"), Path(folder) / "other.txt", limit=4)
    except StreamTooLarge as error:
        print(error)
```

| Argument | Meaning |
|---|---|
| `source` | anything with `read(size)`; short reads are fine |
| `target` | path of the file; replaced if it exists |
| `limit` | most bytes accepted |
| `block` | bytes per read, 256 KiB by default |
| `algorithm` | any name `hashlib.new` knows |

## Benchmark

```bash
velopt bench io.chunked_copy --quick
```

Both variants copy a file of random bytes; size, digest and a checksum of the written file must be
equal. The figure to look at is the peak of memory.

## Time complexity

O(n), as the baseline. Both spend most of it on the hash and the disk.

## Space complexity

O(block), whatever the length. The baseline needs O(n).

## Trade-offs

- For small files there is nothing to gain: the content fits in one block anyway.
- Very small blocks make a Python call for every few bytes. Very large ones only raise the peak.
- If you need the content in memory afterwards, the peak comes back.
- A hop that only passes an upload on need not read it back: size and digest are known from the copy,
  a check of the kind needs only the first bytes of the file, and the next request can be given the
  file itself (see `io.streamed_member`).

## Limitations

- The file is not forced to the disk with `fsync`. After a power failure it may be missing or
  incomplete; add `os.fsync` if that matters.
- A process that is killed cannot remove its hidden `.part` file. Delete old ones now and then.
- `StreamTooLarge` (a `ValueError`) past the limit; `BlockingIOError` when a non-blocking source
  returns `None`; errors of the source and the disk are passed on.
- Blocking. In async code run it in a thread. Calls in several threads do not disturb each other;
  for the same target the last one wins, and on Windows one of them may get a `PermissionError`.

## Tests

`tests/io/chunked_copy` covers the limit at n and n + 1, short reads, empty input, how far the
source is read, an existing target, errors in the middle, and equality with the baseline.
