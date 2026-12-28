"""Uploads of which one is far too large: decode first, or look at the header first."""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image

from velopt.bench import Suite, Variant
from velopt.bench.data import raw_image
from velopt.imaging.check_before_decode import baseline, optimized

Verdict = tuple[str, int, int] | str


@dataclass(frozen=True)
class Uploads:
    files: list[bytes]
    max_pixels: int


def encoded(image: Image.Image, kind: str) -> bytes:
    output = io.BytesIO()
    image.save(output, kind)
    return output.getvalue()


def uploads(side: int) -> Uploads:
    """Three pictures of ``side`` × ``side`` and two of nine times the area, which are refused."""
    raw = raw_image("photo", side, side)
    picture = Image.frombytes("RGB", (side, side), raw.pixels)
    huge = Image.new("RGB", (side * 3, side * 3), "white")
    files = [encoded(picture, kind) for kind in ("PNG", "JPEG", "GIF")]
    return Uploads([*files, encoded(huge, "PNG"), encoded(huge, "JPEG")], side * side)


def _with(check: Callable[..., optimized.ImageInfo]) -> Callable[[Uploads], list[Verdict]]:
    def run(given: Uploads) -> list[Verdict]:
        verdicts: list[Verdict] = []
        for data in given.files:
            try:
                info = check(data, max_pixels=given.max_pixels)
            except optimized.ImageTooLarge:
                verdicts.append("too large")
            else:
                verdicts.append((info.format, info.width, info.height))
        return verdicts

    return run


SUITE = Suite(
    technique="imaging.check_before_decode",
    variants=(
        Variant("decode, then check", _with(baseline.check_image)),
        Variant("library's open only", _with(baseline.check_opened)),
        Variant("header only", _with(optimized.check_image)),
    ),
    datasets={
        "small": lambda: uploads(200),
        "medium": lambda: uploads(600),
        "large": lambda: uploads(1500),
    },
    observe=lambda verdicts: {"refused": verdicts.count("too large")},
    notes="every variant must accept and refuse the same files and read the same sizes",
)
