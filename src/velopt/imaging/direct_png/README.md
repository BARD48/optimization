# Direct PNG encoding

`imaging.direct_png`

## Problem

A renderer gives you a page as raw bytes, and you need a PNG. The usual path wraps the bytes in an
image object, which copies them, and the library then tries several filters on every row before it
compresses. For pages of text that work seldom pays.

## When to use it

- The pixels are already in memory as 8 bit grey, grey with alpha, RGB or RGBA.
- Many pages are encoded, and the PNG is an intermediate file whose exact size matters less than
  the CPU it costs.
- You want PNG output without installing an imaging library: this module needs only the standard
  library.

## Approach

A PNG is a signature, a header, the rows with one filter byte in front of each, compressed by
zlib, and an end marker. Write exactly that from the buffer you already have.

## Baseline implementation

[baseline.py](baseline.py) builds a Pillow image from the bytes and saves it. The library copies
the pixels and chooses one of five filters for each row.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks the buffer against width, height and stride, so that a wrong size is an error and not a
   skewed picture.
2. Writes the signature and the `IHDR` chunk.
3. Feeds each row to one zlib stream: a filter byte, then a view of the row, without a copy.
   Padding at the end of a row is skipped.
4. Collects the stream in `IDAT` chunks, each with its length and CRC-32, and closes with `IEND`.

`row_filter="up"` stores each byte minus the byte above it. A whole row is subtracted as one big
integer: the high bit of each byte is masked out so that no byte borrows from the next one, and is
corrected afterwards.

## Usage

```python
from velopt.imaging import encode_png

pixels = bytes([255, 0, 0, 0, 0, 255])  # one red and one blue pixel
data = encode_png(pixels, width=2, height=1, mode="RGB")
```

| Argument | Meaning |
|---|---|
| `pixels` | `bytes`, `bytearray` or a contiguous `memoryview`, top row first |
| `mode` | `"L"`, `"LA"`, `"RGB"` or `"RGBA"` |
| `stride` | bytes from one row's start to the next; default: no padding |
| `level` | zlib level, -1 to 9; default 1 |
| `row_filter` | `"none"` or `"up"` |
| `max_pixels` | refuse larger images before any work is done |

Run the example with `velopt demo imaging.direct_png`.

## Benchmark

```bash
velopt bench imaging.direct_png --quick
```

Every file is opened with another decoder, and size, mode and pixels are compared before anything
is timed. The sizes of a text, a scanned and a photographic page are reported apart, because the
trade-off is different for each.

## Time complexity

O(width × height), dominated by zlib. The baseline has the same order with a larger constant: it
filters each row five times.

## Space complexity

The compressed output plus one row. The baseline also holds a second full copy of the pixels.

## Trade-offs

- **Use it at low compression levels.** There, the filtering and copying it leaves out are a large
  part of the work. At higher levels compression itself decides, and imaging libraries often bring
  a faster zlib than the one Python uses, so the library can be quicker. The benchmark shows both
  levels: measure on your own machine.
- Photographs compress worse without a filter. Use `row_filter="up"`, or stay with the library
  when file size matters most.
- Rows reach zlib one at a time from Python. For very small images the calls can weigh more than
  the compression they replace.
- If you already hold an image object, there is no copy to save.

## Limitations

- 8 bits per channel. No palette, 16 bit samples or interlacing.
- **No metadata**: resolution (DPI), colour profile, gamma and text are not written. If a later
  step reads the DPI from the file, pass it along separately.
- The result has the same pixels as the library's file, not the same bytes.
- `PngError` (a `ValueError`) is raised for an unknown mode, a bad level, a side of zero or above
  2^31 - 1, a stride shorter than a row, a buffer of the wrong length or too many pixels.

## Tests

`tests/imaging/direct_png` checks every chunk's length and checksum with a reader of its own,
compares pixels with an independent library, and covers one-pixel images, all modes, alpha,
padding, wrong lengths and size limits.
