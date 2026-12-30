"""Look at one line of a page in detail, and compare with cutting it from the whole page."""

from __future__ import annotations

import math

import pypdfium2 as pdfium

from velopt.bench.pdfs import make_pdf
from velopt.documents.crop_region import baseline, render_region


def main() -> None:
    scale = 4.0
    with pdfium.PdfDocument(make_pdf(["text"])) as document:
        page = document[0]
        width, height = (math.ceil(side * scale) for side in page.get_size())
        box = (200, 160, 1400, 260)
        region = render_region(page, box, scale=scale)
        cut = baseline.render_region(page, box, scale=scale)
        page.close()
    print(f"whole page at this scale: {width} x {height}, {width * height * 3:,} bytes")
    print(f"region: {region.width} x {region.height}, {len(region.packed()):,} bytes")
    print("same pixels as cut from the whole page:", region.packed() == cut.packed())
    dark = sum(value < 128 for value in region.packed()[::3])
    print("there are letters in it:", dark > 0)


if __name__ == "__main__":
    main()
