"""A thousand clients ask for a picture, each in the width of its window."""

from __future__ import annotations

import random

from velopt.caching.parameter_snapping import snap


def main() -> None:
    pick = random.Random(3)
    asked = [pick.randint(200, 1500) for _ in range(1000)]
    allowed = (320, 640, 960, 1280, 1600)
    print(f"1000 requests with {len(set(asked))} different widths")
    print(f"after snapping: {len({snap(width, allowed) for width in asked})} different widths")
    for width in (320, 321, 700, 1500):
        nearest = snap(width, allowed, never_smaller=False)
        print(f"  asked {width:>4}: next larger {snap(width, allowed):>4}, nearest {nearest:>4}")
    try:
        snap(5000, allowed)
    except ValueError as error:
        print(f"  asked 5000: {error}")


if __name__ == "__main__":
    main()
