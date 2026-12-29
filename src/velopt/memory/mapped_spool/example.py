"""Hash an archive on disk and read one member of it, without reading it whole."""

from __future__ import annotations

import hashlib
import tempfile
import zipfile

from velopt.memory.mapped_spool import mapped_body


def main() -> None:
    with tempfile.SpooledTemporaryFile(max_size=1 << 16) as body:
        with zipfile.ZipFile(body, "w") as archive:
            archive.writestr("big.bin", bytes(1 << 20))
            archive.writestr("note.txt", "hello")
        with mapped_body(body) as content:
            print("mapped:", content.mapped, "bytes:", len(content.view))
            print("sha256:", hashlib.sha256(content.view).hexdigest()[:16])
            with zipfile.ZipFile(content.reader()) as archive:
                print("note:", archive.read("note.txt").decode())


if __name__ == "__main__":
    main()
