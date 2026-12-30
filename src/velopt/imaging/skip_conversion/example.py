"""Ask for a mode the image has, and for one it has not."""

from __future__ import annotations

from PIL import Image

from velopt.imaging.skip_conversion import baseline, ensure_mode


def main() -> None:
    page = Image.new("RGB", (1240, 1754), "white")
    print("always convert gives the same object:", baseline.ensure_mode(page, "RGB") is page)
    print("ensure_mode gives the same object:   ", ensure_mode(page, "RGB") is page)

    drawing = Image.new("P", (2, 1))
    drawing.putpalette([255, 0, 0, 0, 0, 255])
    drawing.putpixel((1, 0), 1)
    drawing.info["transparency"] = 1
    colours = ensure_mode(drawing, "RGBA")
    print("palette with a transparent colour -> RGBA:", list(colours.tobytes()))


if __name__ == "__main__":
    main()
