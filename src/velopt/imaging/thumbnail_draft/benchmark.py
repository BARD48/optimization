"""Previews of a photograph, a smooth picture and a page of text, all stored as JPEG."""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageStat

from velopt.bench import Suite, Variant
from velopt.bench.data import raw_image
from velopt.imaging.thumbnail_draft import baseline, optimized

#: Mean difference per channel, in steps of 0 to 255, that still counts as the same preview.
#: Pages of text, all hard edges, come closest to it; photographs stay far below.
TOLERANCE = 2.0


@dataclass(frozen=True)
class Order:
    files: list[bytes]
    longest: int


def jpeg(image: Image.Image, **options: object) -> bytes:
    output = io.BytesIO()
    image.save(output, "JPEG", quality=90, **options)
    return output.getvalue()


def smooth(width: int, height: int) -> Image.Image:
    bands = [Image.linear_gradient("L"), Image.radial_gradient("L"), Image.linear_gradient("L")]
    return Image.merge("RGB", [band.resize((width, height)) for band in bands])


def _order(width: int, height: int, longest: int) -> Order:
    raw = [raw_image(kind, width, height) for kind in ("photo", "text")]
    pictures = [Image.frombytes("RGB", (width, height), page.pixels) for page in raw]
    return Order([jpeg(p) for p in (*pictures, smooth(width, height))], longest)


def _with(decode: Callable[..., Image.Image], **options: int) -> Callable[..., list[Image.Image]]:
    return lambda order: [decode(data, order.longest, **options) for data in order.files]


def difference(one: Image.Image, other: Image.Image) -> float:
    """The mean difference of the channel that differs most."""
    return max(ImageStat.Stat(ImageChops.difference(one, other)).mean)


def same_preview(expected: list[Image.Image], result: list[Image.Image]) -> bool:
    """Same size and mode, and no visible difference: see ``TOLERANCE``."""
    return all(
        a.size == b.size and a.mode == b.mode and difference(a, b) <= TOLERANCE
        for a, b in zip(expected, result, strict=True)
    )


SUITE = Suite(
    technique="imaging.thumbnail_draft",
    variants=(
        Variant("full decode", _with(baseline.decode_reduced)),
        Variant("reduced decode", _with(optimized.decode_reduced)),
    ),
    datasets={
        "small": lambda: _order(480, 360, 60),
        "medium": lambda: _order(1240, 1754, 200),
        "large": lambda: _order(2000, 1500, 240),
    },
    equivalent=same_preview,
    observe=lambda previews: {"preview_width": previews[0].width},
    notes=f"previews may differ by {TOLERANCE:g} of 255 steps on average per channel",
)
