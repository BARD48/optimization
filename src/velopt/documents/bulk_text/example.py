"""Read one page both ways and compare the text."""

from __future__ import annotations

import pypdfium2 as pdfium

from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.bulk_text import baseline, page_text


def main() -> None:
    lines = ["Summary", "Three lines, read at once.", "Total: 1,250.00"]
    with pdfium.PdfDocument(make_pdf([Page(lines=lines)])) as document:
        page = document[0]
        text = page_text(page)
        print(f"{len(text)} characters with one call instead of {len(text)}:")
        for line in text.splitlines():
            print(f"  {line}")
        print("same as character by character:", text == baseline.page_text(page))
        page.close()


if __name__ == "__main__":
    main()
