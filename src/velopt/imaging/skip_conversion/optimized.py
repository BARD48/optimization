"""Convert an image to a mode, unless it is in that mode already.

``image.convert("RGB")`` on an RGB image does not return the image: it returns a full copy. Code
that converts "to be safe" at every step therefore copies the same pixels again and again.
"""

from __future__ import annotations

from PIL import Image


def ensure_mode(image: Image.Image, mode: str) -> Image.Image:
    """Return ``image`` itself if its mode is ``mode``, else a converted copy.

    **The result may be the argument.** Do not draw on it, paste into it or close it unless that is
    also meant for the original; call ``.copy()`` first if in doubt. A lazily opened file is loaded
    either way, so the pixels are there even if the file is closed afterwards.

    A conversion is the library's own: a palette image becomes its colours, a transparent colour
    becomes alpha if ``mode`` has alpha, and alpha is dropped, not blended, if ``mode`` has none.
    Raises ``ValueError`` for a mode the image cannot be converted to.
    """
    if image.mode == mode:
        image.load()
        return image
    return image.convert(mode)
