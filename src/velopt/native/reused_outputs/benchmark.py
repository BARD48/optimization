"""Numbers split by ``frexp``, and the character boxes of PDF pages (needs ``pypdfium2``)."""

from __future__ import annotations

import ctypes
import random
from collections.abc import Callable
from dataclasses import dataclass
from importlib.util import find_spec
from typing import Any

from velopt.bench import Suite, Variant
from velopt.native.reused_outputs import baseline, optimized
from velopt.native.reused_outputs.example import c_frexp


@dataclass(frozen=True)
class Job:
    function: Any
    items: Any
    outputs: list[type[Any]]
    fixed: tuple[Any, ...]
    succeeded: Callable[[Any], object] | None
    opened: tuple[Any, ...] = ()


def _numbers(count: int) -> list[float]:
    draw = random.Random(count)
    return [draw.uniform(-1e6, 1e6) for _ in range(count)]


def _pdf() -> bytes:
    from velopt.bench.pdfs import make_pdf

    return make_pdf(["text"])


def _setup(data: list[float] | bytes) -> Job:
    if not isinstance(data, bytes):
        return Job(c_frexp(), data, [ctypes.c_int], (), None)
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    document = pdfium.PdfDocument(data)
    page = document[0]
    textpage = page.get_textpage()
    return Job(
        raw.FPDFText_GetCharBox,
        range(textpage.count_chars()),
        [ctypes.c_double] * 4,
        (textpage,),
        bool,
        (textpage, page, document),
    )


def _teardown(job: Job) -> None:
    for handle in job.opened:
        handle.close()


def _with(read: Callable[..., list[tuple[Any, ...]]]) -> Callable[[Job], list[tuple[Any, ...]]]:
    return lambda job: read(
        job.function, job.items, job.outputs, fixed=job.fixed, succeeded=job.succeeded
    )


SUITE = Suite(
    technique="native.reused_outputs",
    variants=(
        Variant("new holders for each item", _with(baseline.read_each), _setup, _teardown),
        Variant("one set of holders", _with(optimized.read_each), _setup, _teardown),
    ),
    datasets={
        "small": lambda: _numbers(4),
        "medium": lambda: _numbers(20_000),
        "large": (_pdf if find_spec("pypdfium2") is not None else lambda: _numbers(100_000)),
    },
    observe=lambda rows: {"items": len(rows)},
    notes="four items do not pay: making one set of holders is then most of the work;"
    " large is the character boxes of a page, or more numbers without pypdfium2",
)
