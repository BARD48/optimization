"""Encode a page with Python's zlib and with whatever is installed, and compare the pixels."""

from __future__ import annotations

import time

from velopt.bench.data import raw_image
from velopt.native.direct_png import PngError, baseline, encode_png_native, optimized
from velopt.native.direct_png.benchmark import pixels_of


def main() -> None:
    page = raw_image("text", 1240, 1754, "RGB", padding=8)
    start = time.perf_counter()
    usual = baseline.encode_png(page.pixels, page.width, page.height, stride=page.stride)
    middle = time.perf_counter()
    file = encode_png_native(page.pixels, page.width, page.height, stride=page.stride)
    end = time.perf_counter()
    print(f"compiled extension installed: {optimized._native is not None}")
    print(f"page: {page.width} x {page.height} {page.mode}, {len(page.pixels):,} bytes of pixels")
    print(f"python and zlib:   {len(usual):>9,} bytes in {(middle - start) * 1000:6.1f} ms")
    print(f"encode_png_native: {len(file):>9,} bytes in {(end - middle) * 1000:6.1f} ms")
    print(f"same pixels: {pixels_of(usual) == pixels_of(file)}")
    try:
        encode_png_native(page.pixels, page.width, page.height + 1, stride=page.stride)
    except PngError as error:
        print(f"a row too many: {error}")


if __name__ == "__main__":
    main()
