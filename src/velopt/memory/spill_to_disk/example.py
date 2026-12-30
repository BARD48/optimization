"""Collect a small and a large download, and stop one that is too large."""

from __future__ import annotations

from functools import partial

from velopt.memory.spill_to_disk import SpillBuffer, SpillLimit


def main() -> None:
    for chunks in (3, 300):
        with SpillBuffer(threshold=100_000, maximum=5_000_000) as body:
            for number in range(chunks):
                body.write(bytes([number % 256]) * 4096)
            size = body.tell()
            body.seek(0)
            total = sum(map(sum, iter(partial(body.read, 65536), b"")))
            print(f"{size:>9,} bytes, on disk: {body.on_disk}, sum of all bytes: {total:,}")
    try:
        with SpillBuffer(threshold=1000, maximum=10_000) as body:
            while True:
                body.write(b"x" * 4096)
    except SpillLimit as error:
        print("stopped:", error)
    print("closed, temporary file removed:", body.closed)


if __name__ == "__main__":
    main()
