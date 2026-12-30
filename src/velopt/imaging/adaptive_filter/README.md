# Row filter from a trial

`imaging.adaptive_filter`

## Problem

A PNG may store each row as differences to the row above. That shrinks photographs and gradients,
and it makes text pages larger, because it blurs the repeats zlib would have found. One fixed
choice is therefore wrong for part of a mixed set of pages.

## When to use it

- You write PNG rows yourself, for example with `imaging.direct_png`, and choose the filter.
- The set is mixed: text, scans, photographs, drawings.

## Approach

Compress a few rows both ways and take the filter that made them smaller.

## Baseline implementation

[baseline.py](baseline.py) returns the same filter for every image.

## Optimized implementation

[optimized.py](optimized.py):

1. Takes a few bands of neighbouring rows, spread over the height. A small image is taken whole.
2. Subtracts the row above from every row of the band. A whole band is one subtraction of big
   integers, with the high bit of each byte kept apart so that no byte borrows from the next.
3. Compresses the plain and the filtered rows and compares the two sizes. Equal means `"none"`.

## Usage

```python
from velopt.imaging import choose_row_filter, encode_png

width, height = 256, 128
slope = bytes((x + y) // 2 for y in range(height) for x in range(width))
chosen = choose_row_filter(slope, width, height)
data = encode_png(slope, width, height, "L", row_filter=chosen)
print(chosen, len(data))
```

`row_bytes` is the length of a row in bytes, not in pixels; `stride` is the distance between two
rows if there is padding. `level` should be the level the image will be written with.

## Benchmark

```bash
velopt bench imaging.adaptive_filter --quick
```

A text page, a photograph and a gradient are written with no filter, always with the up filter, and
with the chosen one. All files are decoded and compared first. The figure to read is the size, for
each picture and in total; the time includes the trial.

## Time complexity

O(sampled rows × row length) for the choice, independent of the height.

## Space complexity

Three copies of one band of rows, and the compressed sample.

## Trade-offs

- The trial costs time on every image. For a set that is all text or all photographs, a fixed
  filter gives the same files for less.
- A page with a photograph in one corner gets one filter for all of it. An encoder that decides for
  every row does better there and costs more on every page.
- The filter itself makes writing slower. If only speed counts, use no filter.
- If the smaller file must be chosen for certain, encode both ways in full and see
  `serialization.abandon_larger`, which stops the loser as soon as it cannot win.

## Limitations

- Two filters only: none and up. PNG has three more.
- It is an estimate. The sample can miss a small picture. In large, very smooth or almost empty
  images it cannot see repeats that lie further apart than a band, and can choose the clearly
  larger file; the large data set of the benchmark has such a gradient. The pixels are right all
  the same.
- `ValueError` for sizes below 1, a stride shorter than a row, or a buffer too short.
- No state: safe to call from any number of threads.

## Tests

`tests/imaging/adaptive_filter` checks the choice against the real file sizes, that rows outside
the sample cannot change it, that the work does not grow with the height, padding, one-row images,
the subtraction against a plain loop, and the errors.
