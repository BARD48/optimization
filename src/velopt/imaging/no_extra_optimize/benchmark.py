"""``optimize=True`` against ordinary levels, on text, scanned and photographic pages."""

from __future__ import annotations

import io
from collections.abc import Callable
from typing import Any

from PIL import Image

from velopt.bench import Suite, Variant
from velopt.bench.data import raw_image
from velopt.imaging.no_extra_optimize import baseline, optimized

KINDS = ("text", "scan", "photo")


def pages(width: int, height: int) -> list[Image.Image]:
    """One page of each kind, as image objects."""
    made = [raw_image(kind, width, height) for kind in KINDS]
    return [Image.frombytes(p.mode, (p.width, p.height), p.pixels) for p in made]


def _level(level: int) -> Callable[[list[Image.Image]], list[bytes]]:
    return lambda images: [optimized.save_png(image, level=level) for image in images]


def same_pixels(expected: list[bytes], result: list[bytes]) -> bool:
    """Open both files again and compare size, mode and every pixel."""

    def facts(data: bytes) -> tuple[Any, ...]:
        with Image.open(io.BytesIO(data)) as image:
            return image.size, image.mode, image.tobytes()

    return len(expected) == len(result) and all(
        facts(a) == facts(b) for a, b in zip(expected, result, strict=True)
    )


SUITE = Suite(
    technique="imaging.no_extra_optimize",
    variants=(
        Variant("optimize=True", lambda images: [baseline.save_png(image) for image in images]),
        Variant("level 6", _level(6)),
        Variant("level 3", _level(3)),
    ),
    datasets={
        "small": lambda: pages(120, 90),
        "medium": lambda: pages(320, 240),
        "large": lambda: pages(400, 560),
    },
    equivalent=same_pixels,
    observe=lambda files: {
        f"{kind}_bytes": len(data) for kind, data in zip(KINDS, files, strict=True)
    },
    notes="weigh the time against the file sizes, which are given for each kind of page",
)
