# Preview from a reduced decode

`imaging.thumbnail_draft`

## Problem

To show a preview of a few hundred pixels, the whole photograph is decoded, all its millions of
pixels, and nearly all of them are averaged away right after.

## When to use it

- Previews, thumbnails, a first rough look by a classifier, from JPEG files much larger than the
  result.

## Approach

JPEG stores blocks of 8 × 8 pixels as frequencies, and a decoder can rebuild each block at half, a
quarter or an eighth of its size. Ask it for the smallest of these that is still larger than the
preview, and resize from there.

## Baseline implementation

[baseline.py](baseline.py) decodes everything and then resizes.

## Optimized implementation

[optimized.py](optimized.py) computes the preview's size from the header, asks the decoder for a
picture at least `margin` times that size (`Image.draft`), and does the last step with the same
high quality resize as the baseline. The decoder never goes below the size it was asked for.

## Usage

```python
import io

from PIL import Image

from velopt.imaging import decode_reduced

file = io.BytesIO()
Image.new("RGB", (3000, 2000), "steelblue").save(file, "JPEG")
preview = decode_reduced(file.getvalue(), longest=300)
print(preview.size)  # (300, 200)
```

## Benchmark

```bash
velopt bench imaging.thumbnail_draft --quick
```

A photograph, a page of text and a smooth picture are turned into previews both ways. The previews
must have the same size and mode and differ by no more than the tolerance named in `benchmark.py`,
a mean difference per channel. Text, all hard edges, uses up most of it.

## Time complexity

Reading the compressed data stays O(file size). Rebuilding and resizing the pixels shrinks with the
square of the reduction, which is at most 8.

## Space complexity

O(pixels of the reduced picture) instead of O(all pixels).

## Trade-offs

- **The pixels are not identical** to those from a full decode. `margin=4` keeps the
  difference small for all kinds of picture, but saves work only if the image is at least eight
  times as large as the preview. `margin=2` helps from four times on; it does well with
  photographs and shows on small text and thin lines.
- Nothing is gained when the preview is nearly as large as the picture, or for formats other than
  JPEG: those are decoded in full.
- Progressive JPEGs gain less, because all their passes have to be read anyway.

## Limitations

- A rotation noted in the metadata is not applied, in both variants.
- An image smaller than `longest` keeps its size.
- It does not limit the size of the input. Check it first, for example with
  `imaging.check_before_decode`.
- `ValueError` for a size below 1; `OSError` from the library for damaged data.
- No state: safe to call from any number of threads.

## Tests

`tests/imaging/thumbnail_draft` checks the sizes for many shapes, that the decoder's picture is
never smaller than asked for, the tolerance on three kinds of picture, grey, CMYK and progressive
files, other formats, small images and damaged data.
