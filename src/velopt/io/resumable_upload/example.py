"""Upload a file over a line that keeps breaking, then through a restart of the server."""

from __future__ import annotations

import hashlib
import io
import tempfile
from collections.abc import Iterator
from pathlib import Path

from velopt.io.resumable_upload import UploadSession, WrongOffset, resume_upload


class BadLine:
    """Lets 300,000 bytes through, then breaks."""

    def __init__(self, session: UploadSession) -> None:
        self.session = session

    def offset(self) -> int:
        have = self.session.offset()
        print(f"  the server has {have:,} bytes")
        return have

    def append(self, offset: int, data: bytes) -> int:
        def carry() -> Iterator[bytes]:
            yield data[:300_000]
            if len(data) > 300_000:
                raise ConnectionResetError
            yield data[300_000:]

        return self.session.append(offset, carry())


def main() -> None:
    data = bytes(range(250)) * 4000
    digest = hashlib.sha256(data).hexdigest()
    with tempfile.TemporaryDirectory() as folder:
        session = UploadSession(folder, "holiday-film", size=len(data), sha256=digest)
        print(f"sending {len(data):,} bytes")
        resume_upload(io.BytesIO(data), len(data), BadLine(session), pause=lambda failures: None)
        again = UploadSession(folder, "holiday-film", size=len(data), sha256=digest)
        print(f"after a restart of the server: {again.offset():,} bytes are still there")
        try:
            again.append(0, b"from the start?")
        except WrongOffset as error:
            print(f"a part at the wrong place is refused: {error}")
        done = again.finish(Path(folder) / "film.bin")
        print(f"complete: {done.name}, same bytes: {done.read_bytes() == data}")


if __name__ == "__main__":
    main()
