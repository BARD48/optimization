"""Rows to PNG with Python's zlib, with Pillow, and with compiled code that keeps no lock."""

from __future__ import annotations

import io
import struct
import zlib
from collections.abc import Callable
from importlib.util import find_spec
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import RawImage, raw_image
from velopt.native.direct_png import baseline, optimized

Encoder = Callable[[list[RawImage]], list[bytes]]


def _pages(width: int, height: int) -> list[RawImage]:
    return [raw_image(kind, width, height) for kind in ("text", "scan", "photo")]


def _python(level: int) -> Encoder:
    def run(pages: list[RawImage]) -> list[bytes]:
        return [
            baseline.encode_png(p.pixels, p.width, p.height, p.mode, stride=p.stride, level=level)
            for p in pages
        ]

    return run


def _pillow(level: int) -> Encoder:
    def run(pages: list[RawImage]) -> list[bytes]:
        from PIL import Image

        files = []
        for page in pages:
            size = (page.width, page.height)
            image = Image.frombytes(page.mode, size, page.pixels, "raw", page.mode, page.stride)
            output = io.BytesIO()
            image.save(output, "PNG", compress_level=level)
            files.append(output.getvalue())
        return files

    return run


def _native(level: int, row_filter: str = "none") -> Encoder:
    def run(pages: list[RawImage]) -> list[bytes]:
        options: dict[str, Any] = {"level": level, "row_filter": row_filter}
        return [
            optimized.encode_png_native(
                p.pixels, p.width, p.height, p.mode, stride=p.stride, **options
            )
            for p in pages
        ]

    return run


def _no_pillow() -> str | None:
    return None if find_spec("PIL") else "Pillow is not installed"


def _no_extension() -> str | None:
    if optimized._native is not None:
        return None
    return "the compiled extension velopt._native is not installed"


def pixels_of(file: bytes) -> tuple[bytes, bytes]:
    """The header and the pixels of a PNG with 8 bit channels, read with ``zlib`` alone."""
    at, header, data = 8, b"", []
    while at < len(file):
        (length,), kind = struct.unpack_from(">I", file, at), file[at + 4 : at + 8]
        body = file[at + 8 : at + 8 + length]
        if kind == b"IHDR":
            header = body
        elif kind == b"IDAT":
            data.append(body)
        at += 12 + length
    width, height, _, colour = struct.unpack_from(">IIBB", header)
    channels = {0: 1, 2: 3, 4: 2, 6: 4}[colour]
    return header, _unfiltered(zlib.decompress(b"".join(data)), width * channels, height, channels)


def _unfiltered(raw: bytes, row: int, height: int, channels: int) -> bytes:
    above, rows = bytearray(row), []
    for y in range(height):
        kind = raw[y * (row + 1)]
        line = bytearray(raw[y * (row + 1) + 1 : (y + 1) * (row + 1)])
        if kind == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, above, strict=True))
        elif kind:
            for x in range(row):
                left = line[x - channels] if x >= channels else 0
                corner = above[x - channels] if x >= channels else 0
                if kind == 1:
                    guess = left
                elif kind == 3:
                    guess = (left + above[x]) // 2
                else:
                    base = left + above[x] - corner
                    near = ((abs(base - v), n, v) for n, v in enumerate((left, above[x], corner)))
                    guess = min(near)[2]
                line[x] = (line[x] + guess) & 255
        rows.append(bytes(line))
        above = line
    return b"".join(rows)


def same_pixels(expected: list[bytes], result: list[bytes]) -> bool:
    """Size, mode and pixels are compared, never the bytes of the files."""

    def facts(file: bytes) -> tuple[Any, ...]:
        if not find_spec("PIL"):
            return pixels_of(file)
        from PIL import Image

        with Image.open(io.BytesIO(file)) as image:
            return image.size, image.mode, image.tobytes()

    return len(expected) == len(result) and all(
        facts(a) == facts(b) for a, b in zip(expected, result, strict=True)
    )


SUITE = Suite(
    technique="native.direct_png",
    variants=(
        Variant("python and zlib, level 1", _python(1)),
        Variant("pillow, level 1", _pillow(1), unavailable=_no_pillow),
        Variant("native, level 1", _native(1), unavailable=_no_extension),
        Variant("native up, level 1", _native(1, "up"), unavailable=_no_extension),
        Variant("python and zlib, level 6", _python(6)),
        Variant("native, level 6", _native(6), unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: _pages(200, 150),
        "medium": lambda: _pages(1240, 1754),
        "large": lambda: _pages(2480, 3508),
    },
    equivalent=same_pixels,
    observe=lambda files: dict(
        zip(("text_bytes", "scan_bytes", "photo_bytes"), map(len, files), strict=True)
    ),
    notes="compare variants of the same level; sizes in bytes per kind of page",
)
