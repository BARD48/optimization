"""Look-ups for pictures that arrive again, written with other encoder settings."""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image

from experiments.imaging.pixel_key import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.data import raw_image


@dataclass(frozen=True)
class Lookups:
    """For each file: which picture it shows, and its key."""

    pictures: list[int]
    keys: list[str]

    @property
    def hits(self) -> int:
        return len(self.keys) - len(set(self.keys))


def files(width: int, height: int) -> list[tuple[int, bytes]]:
    """Four pictures, each saved three times: two levels and another format, the same pixels."""
    made = []
    for number, kind in enumerate(("flat", "text", "scan", "photo")):
        raw = raw_image(kind, width, height)
        image = Image.frombytes("RGB", (width, height), raw.pixels)
        for file_format, options in (
            ("PNG", {"compress_level": 1}),
            ("PNG", {"compress_level": 6}),
            ("BMP", {}),
        ):
            output = io.BytesIO()
            image.save(output, file_format, **options)
            made.append((number, output.getvalue()))
    return made


def _with(key: Callable[[bytes], str]) -> Callable[[list[tuple[int, bytes]]], Lookups]:
    return lambda given: Lookups([n for n, _ in given], [key(data) for _, data in given])


def never_mixed_up(expected: Lookups, result: Lookups) -> bool:
    """Both kinds of key may miss, but neither may join two different pictures."""

    def sound(lookups: Lookups) -> bool:
        owner: dict[str, int] = {}
        pairs = zip(lookups.keys, lookups.pictures, strict=True)
        return all(owner.setdefault(key, picture) == picture for key, picture in pairs)

    return expected.pictures == result.pictures and sound(expected) and sound(result)


SUITE = Suite(
    technique="imaging.pixel_key",
    variants=(
        Variant("hash of the file", _with(baseline.pixel_key)),
        Variant("hash of the pixels", _with(optimized.pixel_key)),
    ),
    datasets={
        "small": lambda: files(200, 150),
        "medium": lambda: files(620, 877),
        "large": lambda: files(960, 1360),
    },
    equivalent=never_mixed_up,
    observe=lambda lookups: {"files": len(lookups.keys), "repeats_found": lookups.hits},
    notes="more repeats are found, and every look-up pays for a full decode",
)
