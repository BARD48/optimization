"""Render only the part of a page that is needed, at the full resolution.

To look at a stamp, a table or one line in detail, the whole page is often rendered at a high
resolution and nearly all of it is cut away. The renderer can place the page so that only the
region falls onto the bitmap: the same pixels, without the rest.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pypdfium2 as pdfium


@dataclass(frozen=True)
class RegionImage:
    """``height`` rows of ``width`` RGB pixels; the rows begin ``stride`` bytes apart."""

    width: int
    height: int
    stride: int
    pixels: memoryview

    def packed(self) -> bytes:
        """A copy of the pixels without the bytes between the rows."""
        row = self.width * 3
        starts = range(0, self.height * self.stride, self.stride)
        return b"".join(self.pixels[start : start + row] for start in starts)


def render_region(
    page: pdfium.PdfPage,
    box: tuple[int, int, int, int],
    *,
    scale: float = 1.0,
    margin: float = 36.0,
) -> RegionImage:
    """Render the pixels ``box = (left, top, right, bottom)`` of an open page in RGB.

    The box counts in pixels of the whole page at ``scale``, from the top left corner; right and
    bottom are exclusive. That page would be ``ceil(width * scale)`` by ``ceil(height * scale)``
    pixels. ``scale=1`` is 72 pixels per inch.

    The renderer smooths a letter that the edge of a bitmap cuts a little differently from a whole
    one. So ``margin`` points (1/72 inch) around the box are rendered as well and left out of the
    result. The pixels then equal those cut from a full rendering, as long as the letters at the
    edge are not larger than the margin; beyond that, or with ``margin=0``, the smoothed edges of
    cut letters and pictures can differ.

    The result is a view into the rendered bitmap and stays valid after the page is closed. Raises
    ``ValueError`` for a box that is empty or reaches beyond the page. PDFium allows one thread at
    a time in the whole process.
    """
    if not scale > 0 or not margin >= 0:
        raise ValueError("scale must be above 0 and margin not negative")
    full_width = math.ceil(page.get_width() * scale)
    full_height = math.ceil(page.get_height() * scale)
    left, top, right, bottom = box
    if not (0 <= left < right <= full_width and 0 <= top < bottom <= full_height):
        raise ValueError(f"{box} is not a region of a page of {full_width} x {full_height} pixels")
    around = math.ceil(margin * scale)
    first_x, first_y = max(0, left - around), max(0, top - around)
    last_x, last_y = min(full_width, right + around), min(full_height, bottom + around)
    # The library takes points and rounds up to pixels; half a pixel less is safe from rounding.
    cut = (first_x, full_height - last_y, full_width - last_x, first_y)
    crop = tuple((pixels - 0.5) / scale for pixels in cut)
    bitmap = page.render(scale=scale, crop=crop, rev_byteorder=True)
    try:
        start = (top - first_y) * bitmap.stride + (left - first_x) * 3
        end = (bottom - first_y - 1) * bitmap.stride + (right - first_x) * 3
        pixels = memoryview(bitmap.buffer).cast("B")[start:end]
        return RegionImage(right - left, bottom - top, bitmap.stride, pixels)
    finally:
        bitmap.close()
