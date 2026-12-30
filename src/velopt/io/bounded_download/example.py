"""Download from a server that behaves, and from one that does not."""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from pathlib import Path

from velopt.bench.servers import LocalServer, Reply, Request
from velopt.io.bounded_download import DownloadError, download


def _flood() -> Iterator[bytes]:
    while True:
        yield bytes(65_536)


def _answer(request: Request) -> Reply:
    if request.path == "/moved":
        return Reply(status=302, headers={"Location": "/good"})
    if request.path == "/loop":
        return Reply(status=302, headers={"Location": "/loop"})
    if request.path == "/endless":
        return Reply(_flood())
    if request.path == "/cut":
        return Reply(b"half", headers={"Content-Length": "8"})
    return Reply(b"content", headers={"Content-Type": "text/plain"})


def main() -> None:
    with LocalServer(_answer) as server, tempfile.TemporaryDirectory() as folder:
        for path in ("/good", "/moved", "/endless", "/cut", "/loop"):
            target = Path(folder) / path[1:]
            try:
                result = download(server.url(path), target, max_bytes=1_000_000, deadline=10)
                print(f"{path:9} stored {result.size} bytes of {result.content_type}")
            except DownloadError as error:
                reason = str(error).partition(f"{path}: ")[2]
                print(f"{path:9} {type(error).__name__}: {reason}")
        print(f"files on disk: {sorted(entry.name for entry in Path(folder).iterdir())}")


if __name__ == "__main__":
    main()
