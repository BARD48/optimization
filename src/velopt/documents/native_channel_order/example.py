"""Render one page both ways; compare the pixels and look at the first coloured one."""

from __future__ import annotations

import pypdfium2 as pdfium

from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.native_channel_order import baseline, render_rgb


def main() -> None:
    # A page of 100 x 50 points, filled with one colour: much red, little blue.
    data = make_pdf([Page(lines=(), width=100, height=50)])
    paint = b"0.8 0.4 0.1 rg 0 0 100 50 re f"
    empty = data[data.index(b"BT /F1") : data.index(b"ET") + 2]
    data = data.replace(empty, paint.ljust(len(empty)))
    with pdfium.PdfDocument(data) as document:
        page = document[0]
        converted = baseline.render_rgb(page, dpi=144)
        direct = render_rgb(page, dpi=144)
        page.close()
    print(f"144 dpi: {direct.width} x {direct.height} pixels, {direct.stride} bytes a row")
    print("first pixel (red, green, blue):", tuple(direct.pixels[:3]))
    print("same pixels as after a conversion:", direct == converted)


if __name__ == "__main__":
    main()
