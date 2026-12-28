# RGB from the renderer

`documents.native_channel_order`

## Problem

PDFium renders pixels as blue, green, red. Nearly everything after it wants red first, so programs
convert each page: every pixel is read and written once more, and the page exists twice meanwhile.

## When to use it

- Pages are rendered with PDFium and passed on as RGB: to an encoder, a model, a window.

## Approach

Ask the renderer for the order you need. PDFium has a flag for it.

## Baseline implementation

[baseline.py](baseline.py) renders in the default order and lets an image library convert it.

## Optimized implementation

[optimized.py](optimized.py) renders with the reversed byte order at an explicit resolution, closes
the bitmap's handle, and returns the buffer itself with its size and row length.

## Usage

```python
import pypdfium2 as pdfium

from velopt.bench.pdfs import make_pdf
from velopt.documents import render_rgb
from velopt.imaging import encode_png

with pdfium.PdfDocument(make_pdf(["text"])) as document:  # or your own file
    page = render_rgb(document[0], dpi=100)
png = encode_png(page.pixels, page.width, page.height, "RGB", stride=page.stride)
print(page.width, page.height, len(png))
```

## Benchmark

```bash
velopt bench documents.native_channel_order --quick
```

Text, scanned and photographic pages are rendered both ways at the same resolution. The bytes must
be equal. Rendering is part of both times; what is saved is the conversion after it.

## Time complexity

O(pixels) both ways, with one pass over the pixels less.

## Space complexity

One buffer of three bytes per pixel. The baseline holds the bitmap and one or two copies of it.

## Trade-offs

- The gain is one pass over the page. Where rendering a page is slow, it is a small part of the
  whole; it still costs nothing to take.
- If the consumer wants BGR, as some computer vision libraries do, keep the default order.

## Limitations

- Three channels on a white background. No transparency, no grey.
- `pixels` is a view of the renderer's buffer. It stays valid after closing page and document.
- The page's width and height in pixels are rounded up.
- `ValueError` for a resolution that is not positive; `PdfiumError` from the library.
- PDFium allows one thread at a time in the whole process.

## Tests

`tests/documents/native_channel_order` compares all bytes with the converted ones for every kind of
page and several resolutions, checks a page of one known colour, the size in pixels, that the
buffer outlives the document, that no image library is needed, and the errors.
