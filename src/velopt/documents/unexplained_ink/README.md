# Send only what the text layer does not explain

`documents.unexplained_ink`

## Problem

A page has a readable text layer and also a picture, a formula or a stamp. Deciding for the whole
page either loses the picture or sends every such page to an expensive reader.

## When to use it

- Pages carry text layers that are right, and some carry something besides.
- The reader that follows (recognition, a vision model) costs by the pixel or is slow.
- If the whole page has no usable text, `documents.render_on_need` decides that more cheaply.

## Approach

Render the page small and grey. Take away the dark pixels inside the boxes of the text layer's
characters, and those of rulings that are already known. Group what is left into regions. Render
only these finely; the text of the text layer stays exactly as it is.

## Baseline implementation

[baseline.py](baseline.py) returns the whole page as one region.

## Optimized implementation

[optimized.py](optimized.py): `find_regions` works on plain bytes. It

1. marks the pixels darker than `dark`;
2. erases the character boxes, grown by a margin, and the rulings. A box that covers an implausible
   part of the page is ignored and counted;
3. collects what is left in a grid of cells, so that a mask of pixels is never lost to a mask of
   cells;
4. joins cells with small gaps between them into groups, sets small groups aside as specks, and
   unites boxes that overlap.

`find_unexplained` renders a pypdfium2 page, takes the boxes of its readable characters, and
returns regions both in the page's own coordinates and as seen, with crop box and rotation applied.

## Usage

```python
import pypdfium2 as pdfium

from velopt.bench.pdfs import make_pdf
from velopt.documents import find_unexplained, render_region

with pdfium.PdfDocument(make_pdf(["mixed"])) as document:  # or your own file
    page = document[0]
    found = find_unexplained(page)
    for region in found.regions:
        box = region.pixel_box(2.0, page.get_size())
        image = render_region(page, box, scale=2.0)
        print(region.page, image.width, image.height)
```

| Result | Meaning |
|---|---|
| `regions` | what to send to the reader |
| `specks` | unexplained marks below `min_cells`; look at them if single dots matter |
| `oversized_boxes` | character boxes too large to be believed |
| `boxes_without_ink` | characters that the text layer has and the picture does not |

## Benchmark

```bash
velopt bench documents.unexplained_ink --quick
```

Text pages, pages with a picture below the text, and scans. Every dark pixel of a picture must lie
in a region, and a page without a picture must give none. The figure to read is the number of
pixels sent. The time of the check is measured; the reader it spares is not.

## Time complexity

O(pixels of the small rendering + pixels of the character boxes + characters), in plain Python.
Rendering many small regions separately draws the page once for each of them.

## Space complexity

A few bytes for each pixel of the small rendering.

## Trade-offs

- The check takes longer than rendering the whole page once. It pays only if the reader costs far
  more than that.
- A picture with wide empty rows, or a scan, comes apart into many strips. Raise `gap`, or send the
  whole page if there are many regions or they cover most of it.
- A region has no context: a reader may understand a figure worse without its caption.
- A larger `margin` hides the smoothed rims of letters better, and also more of what touches them.

## Limitations

- **Ink inside a character box counts as explained.** A strike-through line, a highlight or a mark
  that stays within the letters is not found.
- **Pale content is not seen.** Pixels at `dark` or lighter are paper. Light text on a dark ground
  makes the ground a region.
- The text layer is not checked for being right. A wrong reading in the right place, also an
  invisible layer over a scan, explains its ink.
- Table lines, borders and underlines are regions unless you pass them as `rulings`.
- Form fields are drawn only if you called `init_forms()` on the document.
- `ValueError` for arguments out of range. PDFium allows one thread at a time in the process;
  `find_regions` keeps no state.

## Tests

`tests/documents/unexplained_ink` checks on made images that no ink is ever outside boxes, regions
and specks; that wrong, missing and oversized boxes are reported; on made PDFs that text alone
gives nothing, that pictures, scans and pages without a text layer are returned, and that the
coordinates hold for all rotations with and without a crop box.
