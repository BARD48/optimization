"""Three steps that each want RGB, over pages that mostly are RGB already."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image

from velopt.bench import Suite, Variant
from velopt.bench.data import raw_image
from velopt.imaging.skip_conversion import baseline, optimized

STEPS = 3


@dataclass(frozen=True)
class Converted:
    """The pages after the last step, and how many new images were made on the way."""

    pages: list[Image.Image]
    new_images: int


def _pages(width: int, height: int) -> list[Image.Image]:
    made = [raw_image("photo", width, height, mode) for mode in ("RGB", "RGB", "RGB", "L")]
    return [Image.frombytes(p.mode, (width, height), p.pixels) for p in made]


def _with(ensure: Callable[[Image.Image, str], Image.Image]) -> Callable[..., Converted]:
    def run(pages: list[Image.Image]) -> Converted:
        done, new = [], 0
        for page in pages:
            for _ in range(STEPS):
                result = ensure(page, "RGB")
                new += result is not page
                page = result
            done.append(page)
        return Converted(done, new)

    return run


def same_pages(expected: Converted, result: Converted) -> bool:
    return [(p.size, p.mode, p.tobytes()) for p in expected.pages] == [
        (p.size, p.mode, p.tobytes()) for p in result.pages
    ]


SUITE = Suite(
    technique="imaging.skip_conversion",
    variants=(
        Variant("always convert", _with(baseline.ensure_mode)),
        Variant("only if needed", _with(optimized.ensure_mode)),
    ),
    datasets={
        "small": lambda: _pages(877, 620),
        "medium": lambda: _pages(1240, 1754),
        "large": lambda: _pages(2480, 3508),
    },
    equivalent=same_pages,
    observe=lambda result: {"new_images": result.new_images},
    notes="three RGB pages and a grey one pass through three steps that each want RGB",
)
