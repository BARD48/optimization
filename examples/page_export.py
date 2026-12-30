"""Export many pages as one zip of PNG files, with flat memory.

Pages are rendered and encoded by a pool that lets only a few be ahead of the reader. The encoder
writes PNG straight from the pixels, and the archive is streamed: at no time does the program hold
all pages, all files or the whole archive.

    python examples/page_export.py
"""

from __future__ import annotations

import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

from velopt.bench.data import raw_image
from velopt.concurrency import BoundedExecutor
from velopt.imaging import encode_png
from velopt.io import iter_zip

PAGES = 24


def render(number: int) -> tuple[str, bytes]:
    """Stands in for a renderer that hands over raw pixels, such as a PDF engine."""
    page = raw_image("text" if number % 3 else "scan", 480, 640)
    file = encode_png(page.pixels, page.width, page.height, page.mode, stride=page.stride)
    return f"page-{number + 1:03}.png", file


def members(pool: BoundedExecutor) -> Iterator[tuple[str, list[bytes]]]:
    for name, file in pool.map(render, range(PAGES)):
        yield name, [file]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "pages.zip"
        with BoundedExecutor(max_workers=2, max_waiting=2) as pool, target.open("wb") as out:
            for piece in iter_zip(members(pool)):  # a web framework could send these pieces
                out.write(piece)
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
            damaged = archive.testzip()
        print(f"{len(names)} pages, {names[0]} to {names[-1]}, damaged: {damaged}")
        print(f"pixels: {PAGES * 480 * 640 * 3} bytes, archive: {target.stat().st_size} bytes")
        print("pages ahead of the archive at any time: at most 4")


if __name__ == "__main__":
    main()
