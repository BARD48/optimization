# Resume a broken upload

`io.resumable_upload`

## Problem

A large file is uploaded in one request. The line breaks near the end, and everything is sent
again. On a line that breaks more often than the upload is long, it never arrives.

## When to use it

- Files are large, or the lines are poor: mobile clients, remote sites.
- You control both sides, or the client can be taught two extra calls.

## Approach

The server keeps what arrived and can say how much that is. The client sends parts, each with the
offset where it starts, and after a break asks for the offset and goes on from there.

## Baseline implementation

[baseline.py](baseline.py) sends the file from the beginning in every attempt.

## Optimized implementation

[optimized.py](optimized.py) has both sides:

- `UploadSession` receives. The partial file is the only state, and its length is the offset, so
  the two cannot disagree. A part that breaks off is kept as far as it came. A part at another
  offset is refused with `WrongOffset`, which names the right one. A part that goes beyond the
  declared size is cut away as a whole. `finish` checks size and digest and renames the file.
- `resume_upload` sends. After a lost connection it asks for the offset. It gives up only after
  several failures in a row without progress.

Over HTTP: a `HEAD` request returns `offset()`; a `PATCH` with the offset in a header calls
`append` with the request's stream; `WrongOffset` becomes status 409, `UploadBusy` 423.

## Usage

```python
import hashlib
import io
import tempfile
from pathlib import Path

from velopt.io import UploadSession, resume_upload

data = b"0123456789" * 1000
with tempfile.TemporaryDirectory() as folder:
    session = UploadSession(
        folder, "upload-17", size=len(data), sha256=hashlib.sha256(data).hexdigest()
    )
    session.append(0, data[:4321])  # then the line broke
    resume_upload(io.BytesIO(data), len(data), session, part_bytes=2000)
    print(session.finish(Path(folder) / "data.bin").stat().st_size)
```

## Benchmark

```bash
velopt bench io.resumable_upload --quick
```

A file is sent over a line that breaks three times. The files that arrive must have the same
digest; the bytes sent are reported.

## Time complexity

O(n) bytes plus at most one part per break; the baseline sends up to n for each break. `finish`
reads the file once more for the digest.

## Space complexity

One part in memory at the sender, one piece at the receiver, and the partial file on the disk.

## Trade-offs

- One extra call at the start, one for each break, and a second pass over the file at the end.
- For small files on good lines a single request is simpler and as good.
- Large parts lose nothing on a break when the server stores streams piece by piece; with a proxy
  that collects each request first, a broken part is lost: use smaller ones.

## Limitations

- **One process per upload.** Two processes that append to the same partial file spoil it; the
  digest would show it at the end. Send all parts of an upload to the same one, or lock.
- Give a `sha256`. Without it only the size is checked, and a source that changed between two
  attempts goes unnoticed.
- Uploads that were given up stay on the disk. Delete `.part` files that have not grown for long.
- `finish` cannot be repeated once it succeeded: record in your own data that it is done.
- What was appended is forced to disk only by `finish`. After a power failure the offset may be
  smaller than reported before, and the client has to ask again.
- `UploadError`, with `WrongOffset` and `UploadBusy`; `ValueError` for names with anything but
  lower-case letters, digits, `-` and `_`, which could leave the folder or clash. Errors of the
  stream and the disk are passed on.
- Blocks. Safe for threads; sessions with different names do not affect each other.

## Tests

`tests/io/resumable_upload` breaks an upload at every byte, refuses wrong offsets and parts that are
too long, restarts the server, sends two uploads at once and two parts of the same one, and covers
digests, empty files, sources that end early and lines that never recover.
