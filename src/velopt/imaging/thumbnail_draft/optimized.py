"""Decode a JPEG at a reduced size when only a preview is needed.

JPEG stores blocks of 8 × 8 pixels as frequencies. A decoder can rebuild each block as 4 × 4, 2 × 2
or a single pixel directly, which skips most of the arithmetic and most of the memory. The preview
is then resized from that smaller picture instead of from the full one.
"""

from __future__ import annotations

import io

from PIL import Image


def decode_reduced(data: bytes, longest: int, *, margin: int = 4) -> Image.Image:
    """Return a preview whose longer side is ``longest`` pixels, in the image's proportions.

    An image that is smaller already keeps its size; it is never enlarged. The decoder is asked for
    a picture at least ``margin`` times the preview (it can halve the size up to three times), and
    the last step is an ordinary high quality resize. ``margin=4`` is close to a full decode for
    every kind of picture, and saves work from eight times the preview's size on. ``margin=2`` does
    so from four times on. It is enough for photographs, but shows on the sharp edges of small text.

    Only JPEG has the shortcut. Other formats are decoded in full and give the same preview.
    Raises ``ValueError`` for a size below 1 and the library's ``OSError`` for damaged data. Keeps
    no state, so any number of threads may call it.
    """
    if longest < 1 or margin < 1:
        raise ValueError("longest and margin must be at least 1")
    with Image.open(io.BytesIO(data)) as image:
        width, height = image.size
        scale = min(1.0, longest / max(width, height))
        target = max(1, round(width * scale)), max(1, round(height * scale))
        # Never less than asked for: the decoder picks the next size above, or the full one.
        image.draft(None, (target[0] * margin, target[1] * margin))
        image.load()
        if image.size == target:
            return image.copy()
        return image.resize(target, Image.Resampling.LANCZOS)
