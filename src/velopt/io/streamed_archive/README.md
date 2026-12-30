# Stream a zip archive while it is made

`io.streamed_archive`

## Problem

"Download all" packs many files into a zip archive in memory and then sends it. The archive takes
as much memory as its content, for each user who clicks, and the browser shows nothing until the
last file is compressed.

## When to use it

- An archive is made on request and sent at once.
- Its members are large, many, or generated on the way.

## Approach

A zip file can be written from front to back. A member's size and checksum may follow its data,
and the table of contents stands at the end. So nothing has to be kept that was already sent.

## Baseline implementation

[baseline.py](baseline.py) writes the archive into a `BytesIO` and returns its content.

## Optimized implementation

[optimized.py](optimized.py), `iter_zip`, is a generator:

1. Gives the standard `zipfile` a target that can only be written to. The module then uses the
   form of the format that needs no way back.
2. Opens one member at a time, reads it in blocks, and yields the output whenever `block` bytes
   have come together.
3. Stores members that are compressed already (`.jpg`, `.docx`, `.gz` and others) as they are.
4. Compares size and time of change of each file before and after reading it. If they differ, it
   raises `SourceChanged`.
5. After an error writes no table of contents, so that a broken archive cannot pass for a whole
   one.

## Usage

```python
import io
import zipfile

from velopt.io import iter_zip

rows = (b"%d\n" % number for number in range(1000))
members = [("readme.txt", [b"hello"]), ("data/rows.csv", rows)]  # or (name, path of a file)
received = io.BytesIO()
for piece in iter_zip(members):  # hand this iterator to your web framework
    received.write(piece)
with zipfile.ZipFile(received) as archive:
    print(archive.namelist(), archive.testzip())
```

| Argument | Meaning |
|---|---|
| `members` | pairs of a name and a path or an iterable of `bytes`; may be a generator |
| `stored` | endings that are not compressed again; `()` compresses everything |
| `block` | bytes per read and, roughly, per piece |

## Benchmark

```bash
velopt bench io.streamed_archive --quick
```

Texts and incompressible files are packed and written to a file. Names, sizes and checksums read
back from the archives must be equal. Look at the peak of memory; a third variant shows what
leaving out the second compression alone brings.

## Time complexity

O(content), as the baseline. Members that are stored cost only a checksum.

## Space complexity

O(block), plus a short entry for each member in the table of contents. The baseline holds the whole
archive.

## Trade-offs

- The final size is not known when the first byte leaves: no `Content-Length`, so no progress bar
  and no resuming.
- An error in the middle can no longer become an error page. Cut the connection, as servers do
  when the iterator raises.
- If the same archive is requested often, make it once and keep it.
- Storing instead of compressing makes the archive a little larger.

## Limitations

- Programs that unpack from a stream cannot read **stored** members written like this, because
  their size comes after them. All that open the finished file can. Use `stored=()` for the
  former.
- Members use the 64 bit fields of the format, which very old programs do not know.
- A change that keeps size and time of change is not noticed. Members from iterables cannot be
  checked, and get the date 1 January 1980.
- `ValueError` for names that are empty, repeated, absolute, end with `/` or contain `..`, a
  backslash or a drive letter. `SourceChanged` and other errors of the files are `OSError`s.
- A blocking generator for one thread. In async code iterate over it in a thread.

## Tests

`tests/io/streamed_archive` opens the result with `zipfile` and checks every member, compares it
with the baseline, counts what is held back, changes files while they are read, and covers names,
early stops, errors and empty archives.
