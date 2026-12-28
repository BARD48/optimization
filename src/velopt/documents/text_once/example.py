"""Ask one document four questions and count how often its text was extracted."""

from __future__ import annotations

from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.text_once import DocumentText


def main() -> None:
    data = make_pdf([Page(lines=["Invoice", "Date: 2024-05-17"]), "text", "scan"])
    with DocumentText(data) as text:
        print("pages:", len(text))
        print("pages with text:", sum(bool(page) for page in text))
        print("words:", sum(len(page.split()) for page in text))
        print("page of the date:", next(n for n, page in enumerate(text) if "2024-05-17" in page))
        print("extractions:", text.extractions)
    print("still readable after closing:", text[0].splitlines())


if __name__ == "__main__":
    main()
