"""Detailed looks at small regions: cut from the whole page, or rendered alone."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pypdfium2 as pdfium

from velopt.bench import Suite, Variant
from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.crop_region import baseline, optimized

Box = tuple[int, int, int, int]
Render = Callable[..., optimized.RegionImage]


@dataclass(frozen=True)
class Job:
    data: bytes
    scale: float


@dataclass(frozen=True)
class OpenJob:
    document: pdfium.PdfDocument
    scale: float


#: One region per page, as shares of its width and height: left, top, right, bottom.
REGIONS = ((0.1, 0.05, 0.5, 0.12), (0.6, 0.45, 0.95, 0.6), (0.3, 0.85, 0.7, 0.99))


def _job(scale: float, pixels: tuple[int, int] = (620, 877)) -> Job:
    kinds = ("text", "scan", "mixed")
    return Job(make_pdf([Page(kind, pixels=pixels) for kind in kinds]), scale)


def _with(name: str, render: Render) -> Variant:
    def run(job: OpenJob) -> list[bytes]:
        results = []
        for index, (left, top, right, bottom) in enumerate(REGIONS):
            page = job.document[index]
            width, height = page.get_width() * job.scale, page.get_height() * job.scale
            box: Box = (
                int(left * width),
                int(top * height),
                int(right * width),
                int(bottom * height),
            )
            results.append(render(page, box, scale=job.scale).packed())
            page.close()
        return results

    return Variant(
        name,
        run,
        setup=lambda job: OpenJob(pdfium.PdfDocument(job.data), job.scale),
        teardown=lambda job: job.document.close(),
    )


SUITE = Suite(
    technique="documents.crop_region",
    variants=(
        _with("whole page, then cut", baseline.render_region),
        _with("region only", optimized.render_region),
    ),
    datasets={
        "small": lambda: _job(0.6, (310, 440)),
        "medium": lambda: _job(2.0),
        "large": lambda: _job(4.0),
    },
    observe=lambda regions: {"region_bytes": sum(map(len, regions))},
    notes="one region on each of three pages; the pixels must be exactly equal",
)
