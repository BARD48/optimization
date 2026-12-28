"""One producer, several encoders: inline, a pool without a limit, and the bounded pool."""

from __future__ import annotations

import io
import weakref
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from itertools import accumulate

from PIL import Image

from velopt.bench import Suite, Variant
from velopt.bench.data import RawImage, raw_image
from velopt.imaging.encode_pool import baseline, optimized

WORKERS = 4
LIMIT = 6


class RawPage:
    """A freshly rendered page: its own copy of the pixels."""

    def __init__(self, template: RawImage) -> None:
        self.pixels = bytearray(template.pixels)
        self.size = (template.width, template.height)


@dataclass(frozen=True)
class Encoded:
    """The files in order, and the largest number of raw pages that were alive at once."""

    files: list[bytes]
    peak_raw_images: int


def encode(page: RawPage) -> bytes:
    """Pillow releases the interpreter lock while it compresses."""
    output = io.BytesIO()
    image = Image.frombuffer("RGB", page.size, page.pixels, "raw", "RGB", 0, 1)
    image.save(output, "PNG", compress_level=6)
    return output.getvalue()


def produce(templates: Iterable[RawImage], lives: list[int]) -> Iterator[RawPage]:
    """Make the pages one by one and note every birth and death. Keeps no page itself."""

    def make(template: RawImage) -> RawPage:
        page = RawPage(template)
        lives.append(1)
        weakref.finalize(page, lives.append, -1)
        return page

    for template in templates:
        yield make(template)


def _measured(run: Callable[[Iterator[RawPage]], list[bytes]]) -> Callable[..., Encoded]:
    def measured(templates: list[RawImage]) -> Encoded:
        lives: list[int] = []
        files = run(produce(templates, lives))
        return Encoded(files, max(accumulate(lives)))

    return measured


def _bounded(pages: Iterator[RawPage]) -> list[bytes]:
    with optimized.BoundedEncoder(encode, workers=WORKERS, limit=LIMIT) as encoder:
        return list(encoder.encode_all(pages))


def _pages(count: int, width: int, height: int) -> list[RawImage]:
    kinds = [raw_image(kind, width, height) for kind in ("text", "scan", "photo")]
    return [kinds[number % 3] for number in range(count)]


SUITE = Suite(
    technique="imaging.encode_pool",
    variants=(
        Variant("inline", _measured(lambda pages: list(baseline.encode_inline(encode, pages)))),
        Variant(
            "pool without a limit",
            _measured(
                lambda pages: list(baseline.encode_unbounded(encode, pages, workers=WORKERS))
            ),
        ),
        Variant("bounded pool", _measured(_bounded)),
    ),
    datasets={
        "small": lambda: _pages(9, 120, 90),
        "medium": lambda: _pages(24, 320, 240),
        "large": lambda: _pages(18, 480, 360),
    },
    equivalent=lambda expected, result: expected.files == result.files,
    observe=lambda result: {"peak_raw_images": result.peak_raw_images},
    notes=f"{WORKERS} encoder threads, limit {LIMIT}; starting the threads is part of the time",
)
