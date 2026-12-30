"""Make the same preview with a full and with a reduced decode, and compare them."""

from __future__ import annotations

import time

from velopt.imaging.thumbnail_draft import baseline, decode_reduced
from velopt.imaging.thumbnail_draft.benchmark import difference, jpeg, smooth


def main() -> None:
    data = jpeg(smooth(2400, 1600))
    start = time.perf_counter()
    full = baseline.decode_reduced(data, 200)
    middle = time.perf_counter()
    reduced = decode_reduced(data, 200)
    end = time.perf_counter()
    print(f"JPEG of 2400 x 1600 pixels, {len(data):,} bytes")
    print(f"full decode:    {full.size} in {(middle - start) * 1000:6.1f} ms")
    print(f"reduced decode: {reduced.size} in {(end - middle) * 1000:6.1f} ms")
    print(f"mean difference: {difference(full, reduced):.2f} of 255")


if __name__ == "__main__":
    main()
