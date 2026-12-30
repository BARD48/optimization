"""Refuse a small file that would decode to a very large picture."""

from __future__ import annotations

import struct
import zlib

from velopt.imaging.check_before_decode import (
    ImageHeaderError,
    ImageTooLarge,
    check_image,
    image_size,
)


def announced(width: int, height: int) -> bytes:
    """Only the beginning of a PNG: signature and header chunk."""
    header = b"IHDR" + struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    checksum = struct.pack(">I", zlib.crc32(header))
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + header + checksum


def main() -> None:
    for width, height in ((800, 600), (100_000, 100_000)):
        data = announced(width, height)
        try:
            info = check_image(data, max_pixels=50_000_000)
            print(f"{len(data)} bytes read: {info.format} {info.width} x {info.height}, accepted")
        except ImageTooLarge as error:
            print(f"{len(data)} bytes read: refused, {error}")
    try:
        image_size(announced(800, 600)[:20])
    except ImageHeaderError as error:
        print(f"20 bytes read: {error}")


if __name__ == "__main__":
    main()
