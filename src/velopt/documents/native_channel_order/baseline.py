"""The usual way: take the renderer's default order and let an image library turn it round."""

from __future__ import annotations

import pypdfium2 as pdfium
from PIL import Image

from velopt.documents.native_channel_order.optimized import RgbPage


def render_rgb(page: pdfium.PdfPage, *, dpi: float = 150) -> RgbPage:
    """Render BGR, read it into an RGB image, and take the bytes out of that again."""
    bitmap = page.render(scale=dpi / 72)
    size = bitmap.width, bitmap.height
    image = Image.frombuffer("RGB", size, bitmap.buffer, "raw", "BGR", bitmap.stride, 1)
    pixels = image.tobytes()
    bitmap.close()
    return RgbPage(*size, size[0] * 3, memoryview(pixels))
