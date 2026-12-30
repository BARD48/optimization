"""Save an image as PNG with an ordinary compression level.

``optimize=True`` reads like a free improvement. For a PNG it means: ignore the level that was
asked for and search with the strongest one. The pixels are the same either way, because PNG is
lossless; only the CPU time and a small part of the file size differ.
"""

from __future__ import annotations

import io

from PIL import Image


def save_png(image: Image.Image, *, level: int = 6) -> bytes:
    """Return ``image`` as a PNG file, compressed at ``level`` (0 stores, 9 is the strongest).

    The image is not changed. As with Pillow's own ``save``, a colour profile and a transparent
    colour found in ``image.info`` are written, the resolution is not.

    Raises ``ValueError`` for a level outside 0 to 9 and ``OSError`` for a mode that PNG cannot
    hold, such as CMYK. Different images may be saved by several threads at once.
    """
    if not 0 <= level <= 9:
        raise ValueError(f"level must be between 0 and 9, not {level}")
    output = io.BytesIO()
    image.save(output, "PNG", optimize=False, compress_level=level)
    return output.getvalue()
