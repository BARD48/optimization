"""Encode a rendered page both ways and compare what comes out."""

from __future__ import annotations

import time

from velopt.bench.data import raw_image
from velopt.imaging.direct_png import baseline, encode_png
from velopt.imaging.direct_png.benchmark import same_pixels


def main() -> None:
    page = raw_image("text", 1240, 1754, "RGB", padding=8)
    start = time.perf_counter()
    usual = baseline.encode_png(page.pixels, page.width, page.height, stride=page.stride)
    middle = time.perf_counter()
    direct = encode_png(page.pixels, page.width, page.height, stride=page.stride)
    end = time.perf_counter()
    print(f"page: {page.width} x {page.height} {page.mode}, {len(page.pixels):,} bytes of pixels")
    print(f"library: {len(usual):>9,} bytes in {(middle - start) * 1000:6.1f} ms")
    print(f"direct:  {len(direct):>9,} bytes in {(end - middle) * 1000:6.1f} ms")
    print(f"same pixels: {same_pixels([usual], [direct])}")


if __name__ == "__main__":
    main()
