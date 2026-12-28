"""The usual way: render the whole page and cut the region out of it."""

from __future__ import annotations

import pypdfium2 as pdfium

from velopt.documents.crop_region.optimized import RegionImage


def render_region(
    page: pdfium.PdfPage, box: tuple[int, int, int, int], *, scale: float = 1.0
) -> RegionImage:
    """Every pixel of the page is drawn, and the ones outside the box are thrown away."""
    left, top, right, bottom = box
    bitmap = page.render(scale=scale, rev_byteorder=True)
    start = top * bitmap.stride + left * 3
    end = (bottom - 1) * bitmap.stride + right * 3
    pixels = memoryview(bytes(memoryview(bitmap.buffer).cast("B")[start:end]))
    stride = bitmap.stride
    bitmap.close()
    return RegionImage(right - left, bottom - top, stride, pixels)
