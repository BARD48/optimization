"""An image object, a loop and slice assignment, on packed BGR and on padded BGRA rows."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import RawImage, raw_image
from velopt.imaging.channel_order import baseline, optimized

Swap = Callable[..., Any]


def _pages(width: int, height: int) -> list[RawImage]:
    return [
        raw_image("photo", width, height, "RGB"),
        raw_image("photo", width, height, "RGBA", padding=12),
    ]


def _with(swap: Swap) -> Callable[[list[RawImage]], list[tuple[RawImage, Any]]]:
    def run(pages: list[RawImage]) -> list[tuple[RawImage, Any]]:
        return [(p, swap(p.pixels, p.width, p.height, len(p.mode), stride=p.stride)) for p in pages]

    return run


def without_padding(page: RawImage, pixels: Any) -> bytes:
    """The rows alone: the image object drops the padding, the other two keep it."""
    row = page.width * len(page.mode)
    if len(pixels) == row * page.height:
        return bytes(pixels)
    starts = range(0, page.height * page.stride, page.stride)
    return b"".join(pixels[start : start + row] for start in starts)


def same_pixels(expected: list[tuple[RawImage, Any]], result: list[tuple[RawImage, Any]]) -> bool:
    return all(
        without_padding(*one) == without_padding(*other)
        for one, other in zip(expected, result, strict=True)
    )


SUITE = Suite(
    technique="imaging.channel_order",
    variants=(
        Variant("image object", _with(baseline.swap_red_blue)),
        Variant("loop", _with(baseline.swap_per_pixel)),
        Variant("slices", _with(optimized.swap_red_blue)),
    ),
    datasets={
        "small": lambda: _pages(160, 120),
        "medium": lambda: _pages(480, 640),
        "large": lambda: _pages(900, 1200),
    },
    equivalent=same_pixels,
    notes="the image object drops row padding, the others keep it; the pixels are compared",
)
