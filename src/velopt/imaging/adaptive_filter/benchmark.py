"""PNG files with a fixed row filter and with the one a small trial chooses."""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import RawImage, raw_image
from velopt.imaging.adaptive_filter import baseline, optimized
from velopt.imaging.direct_png.optimized import encode_png

KINDS = ("text", "photo", "gradient")
LEVEL = 6


def gradient(width: int, height: int) -> RawImage:
    """A smooth slope in both directions, as in a rendered background."""
    shades = bytes(value * 200 // (width + height) for value in range(width + height))
    rows = [shades[y : y + width] for y in range(height)]
    return RawImage(b"".join(rows), width, height, "L", width)


def pages(width: int, height: int) -> list[RawImage]:
    made = [raw_image(kind, width, height) for kind in KINDS[:2]]
    return [*made, gradient(width, height)]


def write(choose: Callable[..., str]) -> Callable[[list[RawImage]], list[bytes]]:
    def run(images: list[RawImage]) -> list[bytes]:
        files = []
        for image in images:
            row_filter = choose(image.pixels, image.stride, image.height, level=LEVEL)
            png = encode_png(
                image.pixels,
                image.width,
                image.height,
                image.mode,
                level=LEVEL,
                row_filter=row_filter,
            )
            files.append(png)
        return files

    return run


def decode(data: bytes) -> bytes:
    """The pixels of a PNG that uses the filters 0 and 2 only."""
    width, height, _, colour = struct.unpack(">IIBB", data[16:26])
    row = width * {0: 1, 2: 3, 4: 2, 6: 4}[colour]
    at, body = 8, b""
    while at < len(data):
        (length,) = struct.unpack(">I", data[at : at + 4])
        if data[at + 4 : at + 8] == b"IDAT":
            body += data[at + 8 : at + 8 + length]
        at += length + 12
    raw, above, out = zlib.decompress(body), bytes(row), []
    for start in range(0, height * (row + 1), row + 1):
        line = raw[start + 1 : start + 1 + row]
        if raw[start] == 2:
            line = bytes((a + b) & 255 for a, b in zip(line, above, strict=True))
        out.append(line)
        above = line
    return b"".join(out)


def same_pixels(expected: list[bytes], result: list[bytes]) -> bool:
    return [decode(data) for data in expected] == [decode(data) for data in result]


SUITE = Suite(
    technique="imaging.adaptive_filter",
    variants=(
        Variant("always none", write(baseline.choose_row_filter)),
        Variant("always up", write(lambda *_, **__: "up")),
        Variant("chosen", write(optimized.choose_row_filter)),
    ),
    datasets={
        "small": lambda: pages(160, 120),
        "medium": lambda: pages(320, 440),
        "large": lambda: pages(620, 877),
    },
    equivalent=same_pixels,
    observe=lambda files: {
        **{f"{kind}_bytes": len(data) for kind, data in zip(KINDS, files, strict=True)},
        "total_bytes": sum(map(len, files)),
    },
    time_is_secondary=True,
    notes="the point is the file size of a mixed set; time includes the trial",
)
