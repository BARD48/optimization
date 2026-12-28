# Overlap scan

`memory.overlap_scan`

## Problem

To find out whether a file contains a certain marker, a program reads the file, decompresses it and
uses `in`. The whole content is in memory for one yes or no, and a small compressed file that was
made for the purpose can fill all of it. Reading in blocks solves that, and introduces a classic
mistake: a marker that lies across two blocks is missed.

## When to use it

- Looking for a signature, a tag or an error text in large logs, archives or uploads.
- Deciding early how to treat a file, before it is processed.
- Compressed input from outside.

## Approach

Look at one block at a time and carry the last `len(marker) - 1` bytes over to the next one. No
marker can hide at a border then, and none is seen that is not there. Decompress in pieces of
limited size, count them, and stop at a limit.

## Baseline implementation

[baseline.py](baseline.py) reads all, decompresses all and searches.

## Optimized implementation

[optimized.py](optimized.py), `contains_marker`:

1. Reads blocks from a file or takes them from an iterable.
2. Feeds them to `zlib` with a maximum length for each output piece, so that a block which expands a
   thousandfold is still handled in small pieces.
3. Searches each piece, and the short joint between the last piece and this one.
4. Returns `True` at the first occurrence and reads no further.
5. Refuses to guess: damaged or cut data raises `ScanError`, too much of it `ScanLimit`.

## Usage

```python
import gzip, io
from velopt.memory import contains_marker

log = gzip.compress(b"all fine\n" * 10_000 + b"disk full\n")
print(contains_marker(io.BytesIO(log), b"disk full", compression="gzip"))
print(contains_marker([b"in two bl", b"ocks"], b"blocks"))
```

| Argument | Meaning |
|---|---|
| `compression` | `"none"`, `"zlib"`, `"gzip"` or `"deflate"` (raw, as inside ZIP and PDF files) |
| `block_size` | size of the blocks read and of the pieces decompressed; default 64 KiB |
| `max_output` | most bytes to search after decompression; default 1 GiB |

Run the example with `velopt demo memory.overlap_scan`.

## Benchmark

```bash
velopt bench memory.overlap_scan --quick
```

Three gzip files hold the marker at the start, at the end and not at all. The answers are compared.
`read_*` show how much of each file was read; look at the Python peak too.

## Time complexity

O(bytes up to the marker). The baseline always handles all bytes.

## Space complexity

A few blocks plus the marker, whatever the size of the stream.

## Trade-offs

- If the marker is usually absent or near the end, the time is about the same as before and the gain
  is the memory.
- If the content is needed in full right afterwards, search it there instead of reading it twice.
- For regular expressions or markers of unknown length a fixed overlap is not enough.

## Limitations

- `True` says nothing about the rest of the stream, which was not looked at and may be damaged.
- `ScanError` and `ScanLimit` are `ValueError`s. An empty marker, an unknown compression and wrong
  sizes raise a plain `ValueError`.
- Several gzip streams in a row are read as one, as the `gzip` module does. For `"zlib"` and
  `"deflate"`, what follows the end of the stream is ignored.
- Blocks of an iterable must be `bytes` and should not be huge, since each is searched as a whole.
- The file is read from its current position and stays open. One call works in one thread; it blocks,
  so use a thread in async code.

## Tests

`tests/memory/overlap_scan` puts the border at every position of the marker, plain and compressed,
with blocks down to one byte, and covers near misses, several streams, damaged and cut data, the
limit and early stopping.
