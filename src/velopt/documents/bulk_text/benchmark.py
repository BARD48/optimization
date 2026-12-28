"""The text of all pages, character by character and in one call per page."""

from __future__ import annotations

from collections.abc import Callable

import pypdfium2 as pdfium

from velopt.bench import Suite, Variant
from velopt.bench.pdfs import make_pdf
from velopt.documents.bulk_text import baseline, optimized


def _with(read: Callable[[pdfium.PdfPage], str]) -> Callable[[pdfium.PdfDocument], list[str]]:
    def run(document: pdfium.PdfDocument) -> list[str]:
        texts = []
        for index in range(len(document)):
            page = document[index]
            texts.append(read(page))
            page.close()
        return texts

    return run


def _variant(name: str, read: Callable[[pdfium.PdfPage], str]) -> Variant:
    return Variant(name, _with(read), setup=pdfium.PdfDocument, teardown=lambda pdf: pdf.close())


SUITE = Suite(
    technique="documents.bulk_text",
    variants=(
        _variant("one call per character", baseline.page_text),
        _variant("one call per page", optimized.page_text),
    ),
    datasets={
        "small": lambda: make_pdf(["text"] * 2),
        "medium": lambda: make_pdf(["text"] * 20),
        "large": lambda: make_pdf(["text"] * 60),
    },
    observe=lambda texts: {"characters": sum(map(len, texts))},
    notes="loading the page and its text layer is part of both, and is not made cheaper",
)
