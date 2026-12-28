"""Read blocks of several sizes through one pool and see what it keeps."""

from __future__ import annotations

import io
import zlib

from velopt.memory.buffer_pool import BufferPool


def main() -> None:
    pool = BufferPool(max_idle=2)
    for size in (100_000, 120_000, 70_000, 3_000):
        source = io.BytesIO(b"velopt" * (size // 6 + 1))
        with pool.take(size) as view:
            filled = source.readinto(view)
            print(f"read {filled:>7,} bytes, checksum {zlib.crc32(view):08x}")
        print(f"  idle afterwards: {pool.idle} buffer(s), {pool.idle_bytes:,} bytes")
    try:
        view[0] = 1
    except ValueError as error:
        print(f"using the view after its block: {error}")


if __name__ == "__main__":
    main()
