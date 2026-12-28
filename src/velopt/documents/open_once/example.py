"""Ask for a larger picture until it can be read, and count how often the file was opened."""

from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

from velopt.bench.pdfs import make_pdf
from velopt.documents.open_once import TryAgain, render_with_retry


def main() -> None:
    opens = 0

    def open_document(source: bytes | str | Path) -> pdfium.PdfDocument:
        nonlocal opens
        opens += 1
        return pdfium.PdfDocument(source)

    def recognise(image: Image.Image) -> str:
        """Stands for a recogniser that needs letters of a certain size."""
        if image.width < 1500:
            print(f"  {image.width} x {image.height}: too small, once more")
            raise TryAgain
        print(f"  {image.width} x {image.height}: accepted")
        return "the text of the page"

    data = make_pdf(["scan"])
    print("attempts:")
    result = render_with_retry(data, 0, recognise, open_document=open_document)
    print(f"result: {result!r}, document opened {opens} time")
    try:
        render_with_retry(data, 0, recognise, scales=(0.5, 1.0), open_document=open_document)
    except TryAgain:
        print("no scale was enough: the last error reaches the caller")


if __name__ == "__main__":
    main()
