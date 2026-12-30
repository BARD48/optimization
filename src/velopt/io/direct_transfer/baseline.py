"""The usual way: the application fetches the file from the store and passes it on, or back."""

from __future__ import annotations

import http.client
from collections.abc import Iterator, Mapping
from urllib.parse import quote


def relay_download(
    host: str, port: int, name: str, headers: Mapping[str, str], chunk: int = 65_536
) -> tuple[int, Iterator[bytes]]:
    """Open ``name`` in the store. Returns its size and its pieces, never all of it at once."""
    connection = http.client.HTTPConnection(host, port, timeout=10)
    try:
        connection.request("GET", "/" + quote(name), headers=dict(headers))
        answer = connection.getresponse()
        if answer.status != 200:
            raise FileNotFoundError(f"{name}: status {answer.status}")
    except BaseException:
        connection.close()
        raise

    def pieces() -> Iterator[bytes]:
        try:
            while piece := answer.read(chunk):
                yield piece
        finally:
            answer.close()
            connection.close()

    return int(answer.headers["Content-Length"]), pieces()


def relay_upload(host: str, port: int, name: str, headers: Mapping[str, str], body: bytes) -> None:
    """Hand a body that the application has received on to the store."""
    connection = http.client.HTTPConnection(host, port, timeout=10)
    try:
        connection.request("PUT", "/" + quote(name), body, dict(headers))
        answer = connection.getresponse()
        answer.read()
        if answer.status != 200:
            raise OSError(f"{name}: status {answer.status}")
    finally:
        connection.close()
