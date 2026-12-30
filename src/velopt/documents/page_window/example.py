"""Walk through a document and show which pages exist at each moment."""

from __future__ import annotations

from contextlib import closing

import pypdfium2 as pdfium

from velopt.bench.pdfs import make_pdf
from velopt.documents.page_window import PageImage, iter_pages, render_page


def main() -> None:
    data = make_pdf(["text"] * 6)
    rendered = []

    def render(page: pdfium.PdfPage, index: int, scale: float) -> PageImage:
        rendered.append(index)
        return render_page(page, index, scale)

    for window in (1, 3):
        rendered.clear()
        with closing(iter_pages(data, window=window, render=render)) as pages:
            for page in pages:
                size = f"{page.width} x {page.height}, {len(page.pixels):,} bytes"
                print(f"window {window}: page {page.index} ({size})")
                if page.index == 2:
                    break
        print(f"window {window}: stopped at page 2 of 6, {len(rendered)} pages were rendered\n")


if __name__ == "__main__":
    main()
