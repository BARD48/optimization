# Render a region only

`documents.crop_region`

## Problem

To read a stamp, a table or one line in detail, the whole page is rendered at a high resolution, and
then nearly all of it is cut away. Time and memory grow with the page, not with what is looked at.

## When to use it

- Second looks: a first pass at a low resolution has found where something is.
- Viewers that show a part of a page at a high zoom.

## Approach

Let the renderer place the page so that only the region falls onto the bitmap. What lies outside is
not drawn.

## Baseline implementation

[baseline.py](baseline.py) renders the page and copies the region out of it.

## Optimized implementation

[optimized.py](optimized.py) takes the box in pixels of the whole page at the given scale, so both
ways speak about the same pixels. It renders the box with a small margin and returns a view that
leaves the margin out. The margin is there because the renderer smooths letters that a bitmap's edge
cuts a little differently from whole ones.

## Usage

```python
import pypdfium2 as pdfium

from velopt.bench.pdfs import make_pdf
from velopt.documents import render_region
from velopt.imaging import encode_png

with pdfium.PdfDocument(make_pdf(["text"])) as document:  # or your own file
    region = render_region(document[0], (150, 100, 900, 220), scale=3.0)
png = encode_png(region.pixels, region.width, region.height, "RGB", stride=region.stride)
print(region.width, region.height, len(png))
```

A position found at scale 1 is multiplied by the new scale. `region.packed()` gives the rows
without the bytes between them.

## Benchmark

```bash
velopt bench documents.crop_region --quick
```

One region on each of a text page, a scan and a mixed page is cut from a full rendering and rendered
alone. All pixels must be exactly equal.

## Time complexity

O(pixels of region and margin) for drawing. The page's commands are still read in full, but those
that fall outside the bitmap are skipped early.

## Space complexity

O(pixels of region and margin) instead of O(pixels of the page).

## Trade-offs

- For several regions that together cover much of the page, one full rendering is cheaper. Render
  once and cut.
- For tiny regions the margin is most of the work. Set it as large as the letters at the edge, not
  larger.
- A larger margin is right for posters and headlines; `margin=0` is right if nothing touches the edge.

## Limitations

- **Tolerance**: pixels equal those of a full rendering if no letter that crosses the edge is
  larger than the margin (36 points unless told otherwise). Otherwise only the smoothed outlines of
  cut letters can differ, not their place. With `margin=0`, the outermost pixels of a cut picture
  can differ too.
- `pixels` has gaps between the rows. Pass `stride` on, or use `packed()`.
- The box is in pixels from the top left, not in PDF coordinates, which start at the bottom left.
- `ValueError` for a box that is empty or outside the page. Form fields are not drawn.
- PDFium allows one thread at a time in the whole process.

## Tests

`tests/documents/crop_region` compares random boxes on all kinds of page and at several scales with
the full rendering, exactly; checks single pixels, the whole page and all borders, odd scales,
rotated pages, large letters with a small and a sufficient margin, that no more than region and
margin is rendered, and the errors.
