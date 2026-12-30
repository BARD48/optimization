"""Find what the text layer of a few pages does not say."""

from __future__ import annotations

import pypdfium2 as pdfium

from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.unexplained_ink import find_unexplained


def main() -> None:
    data = make_pdf(["text", Page("mixed", pixels=(300, 420)), "scan", Page(lines=())])
    labels = ("text only", "text and a picture", "a scan", "an empty page")
    with pdfium.PdfDocument(data) as document:
        for label, page in zip(labels, document, strict=True):
            width, height = page.get_size()
            found = find_unexplained(page)
            covered = sum((r - a) * (b - t) for a, t, r, b in (x.view for x in found.regions))
            print(
                f"{label:19} {found.characters:>4} characters, {len(found.regions)} region(s),"
                f" {covered / (width * height):.0%} of the page"
            )
            page.close()


if __name__ == "__main__":
    main()
