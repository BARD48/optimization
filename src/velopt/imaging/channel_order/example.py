"""Swap a tiny image by hand, then a page, and check it against an image library."""

from __future__ import annotations

from velopt.bench.data import raw_image
from velopt.imaging.channel_order import baseline, swap_red_blue


def main() -> None:
    blue_green_red = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255])
    print("BGR in: ", list(blue_green_red))
    print("RGB out:", list(swap_red_blue(blue_green_red, width=3, height=1)))

    page = raw_image("photo", 640, 480, "RGB")
    swapped = swap_red_blue(page.pixels, page.width, page.height)
    expected = baseline.swap_red_blue(page.pixels, page.width, page.height)
    print(f"{page.width} x {page.height}: same as the image library: {swapped == expected}")
    again = swap_red_blue(swapped, page.width, page.height)
    print(f"swapped twice gives the original: {again == page.pixels}")


if __name__ == "__main__":
    main()
