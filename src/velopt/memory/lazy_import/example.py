"""Name a library at the top, load it at the first use, and report a missing one early."""

from __future__ import annotations

import sys

from velopt.memory.lazy_import import MissingModule, lazy_import

colours = lazy_import("colorsys")
charts = lazy_import("no_such_chart_library", hint="install it to draw charts")


def main() -> None:
    print("named at the top: ", "colorsys" in sys.modules, colours)
    colours.require()
    print("after require():  ", "colorsys" in sys.modules)
    print("grey as HSV:      ", colours.rgb_to_hsv(0.5, 0.5, 0.5))
    print("after its first use:", "colorsys" in sys.modules, colours)
    try:
        charts.require()
    except MissingModule as error:
        print("checked early:", error)


if __name__ == "__main__":
    main()
