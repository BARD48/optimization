"""Store an upload, then refuse one that is a byte too long."""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

from velopt.io.chunked_copy import StreamTooLarge, copy_stream


def main() -> None:
    upload = bytes(range(256)) * 4096
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "upload.bin"
        result = copy_stream(io.BytesIO(upload), target, limit=len(upload))
        print(f"stored {result.size:,} bytes, sha256 {result.digest[:16]}...")
        print(f"same bytes on disk: {target.read_bytes() == upload}")
        try:
            copy_stream(io.BytesIO(upload + b"!"), Path(folder) / "second.bin", limit=len(upload))
        except StreamTooLarge as error:
            print(f"refused: {error}")
        print(f"files left in the folder: {[entry.name for entry in Path(folder).iterdir()]}")


if __name__ == "__main__":
    main()
