"""RGB pixels of text, scanned and photographic pages: converted, or rendered as such."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pypdfium2 as pdfium

from velopt.bench import Suite, Variant
from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.native_channel_order import baseline, optimized

Render = Callable[..., optimized.RgbPage]


@dataclass(frozen=True)
class Job:
    data: bytes
    dpi: int


@dataclass(frozen=True)
class OpenJob:
    document: pdfium.PdfDocument
    dpi: int


def _job(count: int, dpi: int) -> Job:
    kinds = ("text", "scan", "photo")
    pages = [Page(kinds[n % 3], pixels=(310, 440)) for n in range(count)]
    return Job(make_pdf(pages), dpi)


def _with(name: str, render: Render) -> Variant:
    def run(job: OpenJob) -> list[optimized.RgbPage]:
        results = []
        for index in range(len(job.document)):
            page = job.document[index]
            results.append(render(page, dpi=job.dpi))
            page.close()
        return results

    return Variant(
        name,
        run,
        setup=lambda job: OpenJob(pdfium.PdfDocument(job.data), job.dpi),
        teardown=lambda job: job.document.close(),
    )


SUITE = Suite(
    technique="documents.native_channel_order",
    variants=(
        _with("render BGR, convert", baseline.render_rgb),
        _with("render RGB", optimized.render_rgb),
    ),
    datasets={
        "small": lambda: _job(3, 50),
        "medium": lambda: _job(3, 150),
        "large": lambda: _job(6, 200),
    },
    observe=lambda pages: {"pixel_bytes": sum(len(page.pixels) for page in pages)},
    notes="the rendering itself is part of both; only the conversion after it is saved",
)
