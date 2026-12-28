"""Stream an archive of a file, some generated rows and a picture, and open what arrived."""

from __future__ import annotations

import io
import tempfile
import zipfile
from collections.abc import Iterable, Iterator
from pathlib import Path

from velopt.io.streamed_archive import iter_zip


def _rows() -> Iterator[bytes]:
    for number in range(200_000):
        yield b"%d,%d\n" % (number, number * number)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        notes = Path(folder) / "notes.txt"
        notes.write_text("Notes about the data. " * 500)
        members: list[tuple[str, Path | Iterable[bytes]]]
        members = [("notes.txt", notes), ("data/rows.csv", _rows()), ("logo.png", [bytes(5000)])]
        received, pieces = io.BytesIO(), 0
        for piece in iter_zip(members):
            pieces += 1
            received.write(piece)
    print(f"sent {received.tell():,} bytes in {pieces} pieces")
    with zipfile.ZipFile(received) as archive:
        print(f"damaged member: {archive.testzip()}")
        for info in archive.infolist():
            kind = "stored" if info.compress_type == zipfile.ZIP_STORED else "compressed"
            print(f"  {info.filename:14} {info.file_size:>9,} bytes, {kind}")


if __name__ == "__main__":
    main()
