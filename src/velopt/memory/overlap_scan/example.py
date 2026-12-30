"""Search a compressed log, and a small file that becomes very large."""

from __future__ import annotations

import gzip
import io

from velopt.memory.overlap_scan import ScanError, ScanLimit, contains_marker


def main() -> None:
    lines = [f"{n} request served\n".encode() for n in range(200_000)]
    lines[150_000] = b"150000 ERROR disk full\n"
    log = gzip.compress(b"".join(lines), 1)
    print(f"log: {len(log):,} bytes, {sum(map(len, lines)):,} decompressed")
    for marker in (b"ERROR disk", b"ERROR network"):
        print(
            f"  {marker.decode()!r}:", contains_marker(io.BytesIO(log), marker, compression="gzip")
        )

    file = io.BytesIO(log)
    contains_marker(file, b"100 request", compression="gzip")
    print(f"  a marker near the start took {file.tell():,} bytes of the file")

    bomb = gzip.compress(bytes(50_000_000), 9)
    for name, data in (("bomb", bomb), ("cut file", log[:1000])):
        try:
            contains_marker(io.BytesIO(data), b"x", compression="gzip", max_output=1_000_000)
        except (ScanLimit, ScanError) as error:
            print(f"{name} of {len(data):,} bytes: {error}")


if __name__ == "__main__":
    main()
