"""Three images, judged by the size of the file and by their pixels."""

from __future__ import annotations

import random
import struct
import zlib

from velopt.concurrency.cost_estimate import CostModel
from velopt.concurrency.cost_estimate.baseline import SizeModel


def png(width: int, height: int, pixels: bytes) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    rows = b"".join(b"\0" + pixels[at : at + width] for at in range(0, len(pixels), width))
    parts = chunk(b"IHDR", header), chunk(b"IDAT", zlib.compress(rows, 1)), chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + b"".join(parts)


def pixels(data: bytes) -> int:
    """Width times height, read from the first bytes of a PNG file."""
    width, height = struct.unpack(">II", data[16:24])
    return width * height


def main() -> None:
    images = {
        "icon": png(64, 64, bytes(64 * 64)),
        "blank plan": png(6000, 4000, b"\xff" * 6000 * 4000),
        "photo": png(800, 600, random.Random(1).randbytes(800 * 600)),
    }
    by_size = SizeModel(threshold=200_000)
    model = CostModel({"pixels": 1.0}, threshold=5_000_000)
    for name, data in images.items():
        print(f"{name}, {len(data):,} bytes")
        print(f"  by size:   {by_size.estimate({'bytes': len(data)}).explain()}")
        print(f"  by pixels: {model.estimate({'pixels': pixels(data)}).explain()}")
    for _ in range(20):  # every job takes twice as long as the model says
        model.learn(model.estimate({"pixels": 1_000_000}), actual=2_000_000)
    print(f"after 20 outcomes twice as high, the correction is {model.correction:.2f}")


if __name__ == "__main__":
    main()
