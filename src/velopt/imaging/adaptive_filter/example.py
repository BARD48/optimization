"""Choose a filter for three kinds of picture and check the choice against both files."""

from __future__ import annotations

from velopt.imaging.adaptive_filter import choose_row_filter
from velopt.imaging.adaptive_filter.benchmark import KINDS, LEVEL, decode, pages
from velopt.imaging.direct_png.optimized import encode_png


def main() -> None:
    for kind, page in zip(KINDS, pages(320, 240), strict=True):
        chosen = choose_row_filter(page.pixels, page.stride, page.height, level=LEVEL)
        files = {
            name: encode_png(
                page.pixels, page.width, page.height, page.mode, level=LEVEL, row_filter=name
            )
            for name in ("none", "up")
        }
        sizes = ", ".join(f"{name}: {len(data):>7,} bytes" for name, data in files.items())
        same = decode(files[chosen]) == page.pixels
        print(f"{kind:8} {sizes}   chosen: {chosen:4}   pixels kept: {same}")


if __name__ == "__main__":
    main()
