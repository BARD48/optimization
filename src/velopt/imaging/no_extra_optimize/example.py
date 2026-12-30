"""Save three kinds of page both ways; compare the sizes and the pixels."""

from __future__ import annotations

import time

from velopt.imaging.no_extra_optimize import baseline, save_png
from velopt.imaging.no_extra_optimize.benchmark import KINDS, pages, same_pixels


def main() -> None:
    for kind, page in zip(KINDS, pages(320, 240), strict=True):
        start = time.perf_counter()
        searched = baseline.save_png(page)
        middle = time.perf_counter()
        ordinary = save_png(page)
        end = time.perf_counter()
        print(
            f"{kind:5}  optimize: {len(searched):>7,} bytes in {(middle - start) * 1000:5.1f} ms"
            f"   level 6: {len(ordinary):>7,} bytes in {(end - middle) * 1000:5.1f} ms"
            f"   same pixels: {same_pixels([searched], [ordinary])}"
        )


if __name__ == "__main__":
    main()
