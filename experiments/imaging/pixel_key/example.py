"""Save one picture with two settings and compare both kinds of key."""

from __future__ import annotations

import io

from PIL import Image

from experiments.imaging.pixel_key import baseline, pixel_key


def main() -> None:
    picture = Image.linear_gradient("L").convert("RGB")
    saved = []
    for level in (1, 9):
        output = io.BytesIO()
        picture.save(output, "PNG", compress_level=level)
        saved.append(output.getvalue())
        print(f"level {level}: {len(saved[-1]):>6,} bytes")
        print(f"  file key  {baseline.pixel_key(saved[-1])[:16]}")
        print(f"  pixel key {pixel_key(saved[-1])[:16]}")
    picture.putpixel((0, 0), (1, 2, 3))
    output = io.BytesIO()
    picture.save(output, "PNG")
    print(f"one pixel changed: {pixel_key(output.getvalue())[:16]}")


if __name__ == "__main__":
    main()
