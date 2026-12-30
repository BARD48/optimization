"""Read a mixed document and show the decision for each page."""

from __future__ import annotations

from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.render_on_need import needs_image, read_pages


def main() -> None:
    data = make_pdf(["text", "scan", Page("mixed", lines=["Page 3 of 3"])])
    for page in read_pages(data, scale=1.0):
        size = f"{page.image.width} x {page.image.height}" if page.image else "none"
        count = len(page.text or "")
        print(f"page {page.index}: {count:>4} characters, {page.decision.reason:15} image: {size}")
    print()
    for label, text in (
        ("a row of dots", "." * 500),
        ("private codes", "\ue001\ue002\ue003 word " * 40),
        ("a paragraph", "Every sentence here is readable and long enough. " * 3),
    ):
        print(f"{label:14} -> {needs_image(text).reason}")


if __name__ == "__main__":
    main()
