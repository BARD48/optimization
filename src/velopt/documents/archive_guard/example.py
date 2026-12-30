"""Unpack a harmless archive, and refuse one that is large, one that climbs and one that lies."""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

from velopt.documents.archive_guard import ArchiveError, ArchiveLimits, extract_archive
from velopt.documents.archive_guard.benchmark import packed


def main() -> None:
    limits = ArchiveLimits(max_files=10, max_total=1_000_000, max_ratio=50)
    lying = packed({"note.txt": b"0123456789" * 100})
    stated, smaller = (1000).to_bytes(4, "little"), (10).to_bytes(4, "little")
    uploads = {
        "harmless": packed({"notes/today.txt": b"All is well.", "readme.txt": b"Hello."}),
        "expanding": packed({"zeros.bin": bytes(900_000)}),
        "climbing": packed({"../outside.txt": b"I should not be here."}),
        "lying": lying.replace(stated, smaller),
    }
    for label, data in uploads.items():
        with tempfile.TemporaryDirectory() as folder:
            try:
                files = extract_archive(io.BytesIO(data), folder, limits)
                names = [path.relative_to(folder).as_posix() for path in files]
                print(f"{label:9} ({len(data):>4} bytes): unpacked {names}")
            except ArchiveError as error:
                left = sum(path.is_file() for path in Path(folder).rglob("*"))
                print(f"{label:9} ({len(data):>4} bytes): {error}; files left: {left}")


if __name__ == "__main__":
    main()
