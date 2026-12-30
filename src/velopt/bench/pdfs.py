"""A tiny PDF writer for benchmarks and tests: known text, known images, the same on every run."""

from __future__ import annotations

import zlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache

from velopt.bench.data import RawImage, raw_image, text

KINDS = ("text", "scan", "mixed", "photo")

_LINE_HEIGHT = 14
_MARGIN = 50


@dataclass(frozen=True)
class Page:
    """One page to write.

    ``text`` holds only text, ``scan`` one grey image, ``photo`` one RGB image and ``mixed`` text
    above a grey image. ``lines=None`` stands for made-up text, see :func:`page_lines`; an empty
    sequence leaves the text out. ``pixels`` is the size of the image inside the page.
    """

    kind: str = "text"
    lines: Sequence[str] | None = None
    width: int = 595
    height: int = 842
    pixels: tuple[int, int] = (620, 877)


def page_lines(number: int, seed: int = 1, count: int = 40) -> list[str]:
    """The text :func:`make_pdf` puts on page ``number`` when the page brings none of its own.

    Only characters of the font's own encoding (Windows-1252), about sixty to a line.
    """
    plain = text(count * 11, seed * 1000 + number).encode("cp1252", "ignore").decode("cp1252")
    lines, line = [], ""
    for word in plain.split():
        if len(line) + len(word) >= 60:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return [*lines, line][:count]


@lru_cache(maxsize=16)
def _picture(kind: str, width: int, height: int, mode: str) -> RawImage:
    return raw_image(kind, width, height, mode)


def _text_stream(lines: Sequence[str], top: int) -> bytes:
    shown = []
    for line in lines:
        raw = line.encode("cp1252")
        for special in (b"\\", b"(", b")"):
            raw = raw.replace(special, b"\\" + special)
        shown.append(b"(" + raw + b") Tj T*")
    start = f"BT /F1 11 Tf {_LINE_HEIGHT} TL {_MARGIN} {top} Td".encode()
    return b"\n".join([start, *shown, b"ET"])


def _image_object(kind: str, size: tuple[int, int], turn: int) -> bytes:
    """An image, its rows rotated by ``turn`` so that no two pages show the same picture."""
    picture = _picture(kind, *size, "RGB" if kind == "photo" else "L")
    cut = turn % picture.height * picture.stride
    body = zlib.compress(picture.pixels[cut:] + picture.pixels[:cut], 1)
    colour = "DeviceRGB" if kind == "photo" else "DeviceGray"
    head = (
        f"<< /Type /XObject /Subtype /Image /Width {size[0]} /Height {size[1]}"
        f" /ColorSpace /{colour} /BitsPerComponent 8 /Filter /FlateDecode /Length {len(body)} >>"
    )
    return head.encode() + b"\nstream\n" + body + b"\nendstream"


def make_pdf(pages: Iterable[Page | str], *, seed: int = 1) -> bytes:
    """Return a PDF 1.4 file. A string stands for a page of that kind with default settings.

    Raises ``ValueError`` for an unknown kind, no pages, or text the font cannot encode.
    """
    chosen = [Page(page) if isinstance(page, str) else page for page in pages]
    if not chosen:
        raise ValueError("a PDF needs at least one page")
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", font]
    kids = []
    for number, page in enumerate(chosen):
        if page.kind not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}, not {page.kind!r}")
        parts, resources = [], "/Font << /F1 3 0 R >>"
        if page.kind != "text":
            kind = "photo" if page.kind == "photo" else "scan"
            objects.append(_image_object(kind, page.pixels, number * 37 + seed))
            resources += f" /XObject << /Im0 {len(objects)} 0 R >>"
            shown = page.height // 2 if page.kind == "mixed" else page.height
            parts.append(f"q {page.width} 0 0 {shown} 0 0 cm /Im0 Do Q".encode())
        if page.kind in ("text", "mixed"):
            lines = page.lines
            if lines is None:
                lines = page_lines(number, seed, 40 if page.kind == "text" else 18)
            parts.append(_text_stream(lines, page.height - _MARGIN))
        content = b"\n".join(parts)
        stream = f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream"
        objects.append(stream)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page.width} {page.height}]"
            f" /Resources << {resources} >> /Contents {len(objects)} 0 R >>".encode()
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    table = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n".encode()
    out += f"startxref\n{table}\n%%EOF\n".encode()
    return bytes(out)
