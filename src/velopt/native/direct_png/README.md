# PNG encoding in compiled code

`native.direct_png`

## Problem

Pages leave a renderer as raw pixels and must become PNG files. Even when the encoder does only what
the format asks for, Python hands each row to `zlib` by itself, and computing the difference
between rows costs more in Python than in any other language.

## When to use it

- Many pages are encoded, and several threads do it at the same time.
- The pixels are in memory as `bytes`, 8 bits for each channel.
- The PNG is an intermediate file: its pixels matter, not its exact bytes.

## Approach

Do everything after the check of the arguments in one compiled call without the interpreter lock:
gather rows into blocks, put the filter byte in front of each, compress, and wrap the stream in
chunks with their checksums.

## Baseline implementation

[baseline.py](baseline.py) writes the same file format with Python's `zlib`, one row at a time.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks mode, size, stride, level and buffer length in Python. The messages are the same with and
   without the extension.
2. Passes a view of the pixels to the extension. A view of `bytes` is read in place; any other
   buffer is copied, because another thread could write to it while the lock is free.
3. The extension subtracts rows byte by byte if asked to, feeds blocks of rows to a deflate written
   in Rust, and closes an `IDAT` chunk whenever it has grown to 256 KiB.
4. If the extension declines or is missing, Python encodes the same view with `zlib`.

## Usage

```python
from velopt.native import PngError, encode_png_native

pixels = bytes([255, 0, 0, 0, 0, 255])  # one red and one blue pixel
data = encode_png_native(pixels, width=2, height=1, mode="RGB")
assert data.startswith(b"\x89PNG")

try:
    encode_png_native(pixels, width=2, height=2)
except PngError as error:
    print(error)
```

| Argument | Meaning |
|---|---|
| `pixels` | `bytes`, `bytearray` or a contiguous `memoryview`, top row first |
| `mode` | `"L"`, `"LA"`, `"RGB"` or `"RGBA"` |
| `stride` | bytes from one row's start to the next; default: no padding |
| `level` | -1 to 9; default 1 |
| `row_filter` | `"none"` or `"up"` |
| `max_pixels` | refuse larger images before any work is done |

Run the example with `velopt demo native.direct_png`.

## Benchmark

```bash
velopt bench native.direct_png --quick
```

Compares Python with `zlib`, Pillow, and the extension on a text, a scanned and a photographic page.
The decoded pixels must be equal; the file sizes are reported for each kind of page. Compare variants
of the same level, and look at size and time together.

## Time complexity

O(width × height), dominated by the compression.

## Space complexity

The compressed file, which exists twice for a moment while it becomes a `bytes` object, one block of
rows, and the working memory of the compressor. A buffer that is not `bytes` is copied as a whole.

## Trade-offs

- **The files are not those of zlib.** At the same level they can be larger or smaller, and they can
  change with a new version of the extension. If files are compared, stored under a hash of their
  content, or tested byte for byte, use one encoder everywhere.
- Low levels gain most. At high levels the compressor's own search decides, in every encoder.
- Pass `bytes` where you can. For a large `bytearray`, the copy costs time and doubles the memory.
- In a server whose cores are all busy, threads that encode in parallel shorten the wait of one
  request and lengthen that of others.

## Limitations

- 8 bits for each channel. No palette, 16 bit samples, interlacing, or metadata such as the
  resolution.
- `PngError` (a `ValueError`) is raised for a wrong mode, level, filter, size, stride or buffer
  length, and for more than `max_pixels` pixels.
- The native call cannot be interrupted. If the system has no memory left while it runs, the process
  ends; in Python the same is a `MemoryError`. Keep `max_pixels` at a sensible value.
- Thread-safe. On an event loop, use a thread.

## Tests

`tests/native/direct_png` runs with the extension and without it. A decoder of its own checks every
chunk, checksum and pixel for all modes, filters, levels and paddings, Pillow reads the same files,
and wrong arguments must raise the same errors as `velopt.imaging.encode_png`.
