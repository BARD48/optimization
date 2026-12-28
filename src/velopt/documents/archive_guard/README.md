# Guarded archives

`documents.archive_guard`

## Problem

A ZIP file of a few kilobytes can unpack to gigabytes, to millions of files, or into folders it has
no business in. Code that calls `extractall` on an upload finds out when the disk is full.

## When to use it

- ZIP files come from outside: uploads, attachments, downloads, and office documents, which are ZIP
  files too.

## Approach

The directory at the end of the file states name and size of every member. Refuse by that first,
before anything is unpacked. Then unpack, count every byte, and stop as soon as a member is not
what the directory said.

## Baseline implementation

[baseline.py](baseline.py) calls `extractall`. It cleans the names, but any number of files and any
size will do.

## Optimized implementation

[optimized.py](optimized.py):

1. `check_archive` compares the number of members, the sum of their sizes and the ratio of unpacked
   to packed bytes with `ArchiveLimits`.
2. It refuses names that are absolute, contain `..`, a backslash, a drive or a device name, or that
   appear twice, and it refuses links, members that share the same packed bytes, encryption and rare
   packing methods.
3. `extract_archive` then writes each member in small chunks. One byte more than stated ends it, and
   so does one byte less, or a wrong checksum.
4. After any error, the files this call has written are removed.

## Usage

```python
import io
import tempfile
import zipfile

from velopt.documents import ArchiveError, ArchiveLimits, extract_archive

upload = io.BytesIO()
with zipfile.ZipFile(upload, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("zeros.bin", bytes(5_000_000))

limits = ArchiveLimits(max_files=100, max_total=50_000_000, max_ratio=100)
with tempfile.TemporaryDirectory() as folder:
    try:
        print(extract_archive(upload, folder, limits))
    except ArchiveError as error:
        print("refused:", error)
```

`check_archive(zip_file, limits)` judges an open `ZipFile` alone, for example before you read a
single member of it.

## Benchmark

```bash
velopt bench documents.archive_guard --quick
```

Both variants unpack an ordinary archive, whose files must be equal, and then receive one that
expands enormously. The figure to read is the number of bytes this second archive could write. For
ordinary archives the guard is no faster; it is there for the others.

## Time complexity

The check is O(members). Unpacking is O(unpacked bytes), and never more than the limits allow.

## Space complexity

The directory, which the ZIP library reads as a whole, and one chunk. On the disk: at most
`max_total` bytes.

## Trade-offs

- Each limit can refuse an honest file. Long tables of zeros or log files pack extremely well: raise
  `max_ratio` for them and keep `max_total` strict.
- For archives from your own programs, `extractall` is enough.
- Strict names refuse some files that would work on one system, such as a name with a colon on
  Linux.

## Limitations

- ZIP only; members stored or deflated, not encrypted. Everything else is refused.
- An archive inside the archive is a file like any other. Whoever opens it must check it again.
- The directory itself is read by the ZIP library before any limit applies. It is part of the file:
  limit the size of uploads as well.
- Use a new, empty folder that nobody else can write to. Links already in it would be followed.
- After an error, folders made on the way can remain. Existing files are never overwritten
  (`FileExistsError`).
- `ArchiveError` is a `ValueError`. Different archives can be unpacked in different threads.

## Tests

`tests/documents/archive_guard` checks every limit exactly and one above it, a list of hostile
names, links, repeated names, overlapping members, encryption, members that state too much or too
little (stored and deflated, with matching and wrong checksums), cut off and damaged files, that
nothing is left after an error, and that ordinary archives unpack as with the library.
