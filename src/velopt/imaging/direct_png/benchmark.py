"""Pillow's save against the direct encoder, on text, scanned and photographic pages."""

from __future__ import annotations

import io
from collections.abc import Callable
from importlib.util import find_spec
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import RawImage, raw_image
from velopt.imaging.direct_png import optimized

Encoder = Callable[[list[RawImage]], list[bytes]]


def _pages(width: int, height: int) -> list[RawImage]:
    return [raw_image(kind, width, height) for kind in ("text", "scan", "photo")]


def _library(level: int) -> Encoder:
    def run(pages: list[RawImage]) -> list[bytes]:
        from velopt.imaging.direct_png import baseline

        return [
            baseline.encode_png(p.pixels, p.width, p.height, p.mode, stride=p.stride, level=level)
            for p in pages
        ]

    return run


def _direct(level: int, row_filter: str = "none") -> Encoder:
    def run(pages: list[RawImage]) -> list[bytes]:
        options: dict[str, Any] = {"level": level, "row_filter": row_filter}
        return [
            optimized.encode_png(p.pixels, p.width, p.height, p.mode, stride=p.stride, **options)
            for p in pages
        ]

    return run


def _no_pillow() -> str | None:
    return None if find_spec("PIL") else "Pillow is not installed"


def same_pixels(expected: list[bytes], result: list[bytes]) -> bool:
    """Open both files with a decoder that wrote neither and compare size, mode and pixels."""
    from PIL import Image

    def facts(data: bytes) -> tuple[Any, ...]:
        with Image.open(io.BytesIO(data)) as image:
            return image.size, image.mode, image.tobytes()

    return len(expected) == len(result) and all(
        facts(a) == facts(b) for a, b in zip(expected, result, strict=True)
    )


SUITE = Suite(
    technique="imaging.direct_png",
    variants=(
        Variant("pillow, level 1", _library(1), unavailable=_no_pillow),
        Variant("direct, level 1", _direct(1)),
        Variant("direct up, level 1", _direct(1, "up")),
        Variant("pillow, level 6", _library(6), unavailable=_no_pillow),
        Variant("direct, level 6", _direct(6)),
    ),
    datasets={
        "small": lambda: _pages(320, 240),
        "medium": lambda: _pages(1240, 1754),
        "large": lambda: _pages(2480, 3508),
    },
    equivalent=same_pixels,
    observe=lambda files: dict(
        zip(("text_bytes", "scan_bytes", "photo_bytes"), map(len, files), strict=True)
    ),
    notes="compare variants of the same level; sizes in bytes per kind of page",
)
