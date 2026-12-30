"""Download to a file with a limit on everything the other side decides.

The server chooses how much it sends, how fast, and where it points to. A plain download trusts it
with all three: an endless answer fills the memory or the disk, a silent one holds the caller for
ever, and a broken one leaves half a file under the right name.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import io
import os
import secrets
import socket
import ssl
import string
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

_REDIRECTS = frozenset({301, 302, 303, 307, 308})
#: Headers that may go to another origin. Any other one could be a credential.
_HARMLESS = frozenset({"accept", "accept-encoding", "accept-language", "user-agent"})


class DownloadError(Exception):
    """The download failed. The target was not touched and no partial file is left."""


class DownloadTooLarge(DownloadError):
    """The answer declares, or turned out to have, more bytes than allowed."""


class DownloadTimeout(DownloadError):
    """The server was silent for too long, or the whole download took too long."""


@dataclass(frozen=True)
class Download:
    path: Path
    size: int
    sha256: str
    url: str
    content_type: str | None


class _Patience:
    """How long the next wait may be: the stall limit, or less when the deadline is nearer."""

    def __init__(self, deadline: float, stall: float, clock: Callable[[], float]) -> None:
        self._end, self._stall, self._clock = clock() + deadline, stall, clock

    def next_wait(self) -> float:
        left = self._end - self._clock()
        if left <= 0:
            raise DownloadTimeout("the download took longer than its deadline")
        return min(left, self._stall)


class _PatientStream(io.RawIOBase):
    """The bytes of a socket. The time allowed is set anew before each wait for them."""

    def __init__(self, sock: socket.socket, patience: _Patience) -> None:
        self._sock, self._patience = sock, patience
        self._raw = sock.makefile("rb", buffering=0)

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int | None:
        self._sock.settimeout(self._patience.next_wait())
        return self._raw.readinto(buffer)

    def close(self) -> None:
        self._raw.close()
        super().close()

    def makefile(self, mode: str) -> io.BufferedReader:
        """What ``http.client`` asks of a socket."""
        return io.BufferedReader(self)


@contextlib.contextmanager
def _network(url: str, patience: _Patience) -> Iterator[None]:
    try:
        yield
    except TimeoutError:
        patience.next_wait()  # raises when it was the deadline and not a stall
        raise DownloadTimeout(f"{url}: the server was silent for too long") from None
    except (http.client.HTTPException, OSError) as error:
        raise DownloadError(f"{url}: {type(error).__name__}: {error}") from error


def download(
    url: str,
    target: str | os.PathLike[str],
    *,
    max_bytes: int,
    deadline: float = 300.0,
    stall: float = 15.0,
    max_redirects: int = 5,
    headers: Mapping[str, str] | None = None,
    tls: ssl.SSLContext | None = None,
    block: int = 1 << 16,
    clock: Callable[[], float] = time.monotonic,
) -> Download:
    """Fetch ``url`` into the file ``target``.

    More than ``max_bytes`` are refused: at once when the server declares the size, otherwise as
    soon as one byte too many arrives. ``stall`` bounds each single wait in seconds, ``deadline``
    the whole download. The body goes to a hidden file next to ``target``, which is renamed over
    it only when it is complete. When a redirect leads to another origin, only ``Accept*`` and
    ``User-Agent`` of ``headers`` go along: any other header could hold a credential.

    Raises :class:`DownloadTooLarge`, :class:`DownloadTimeout`, or :class:`DownloadError` for any
    other status than 200, a cut body, too many or unsafe redirects and network errors. Errors of
    the disk are passed on. Blocks; threads may download at the same time.
    """
    if max_bytes < 0 or deadline <= 0 or stall <= 0 or max_redirects < 0 or block < 1:
        raise ValueError("limits must be positive")
    patience = _Patience(deadline, stall, clock)
    sent = dict(headers or {})
    for _ in range(max_redirects + 1):
        connection = _connect(url, patience, tls)
        try:
            with _network(url, patience):
                response = _ask(connection, url, sent)
            with response:
                if response.status in _REDIRECTS:
                    url, sent = _follow(url, response.headers.get("Location"), sent)
                    continue
                if response.status != 200:
                    raise DownloadError(f"{url}: status {response.status}")
                return _store(url, response, Path(target), max_bytes, block, patience)
        finally:
            connection.close()
    raise DownloadError(f"{url}: more than {max_redirects} redirects")


def _connect(
    url: str, patience: _Patience, tls: ssl.SSLContext | None
) -> http.client.HTTPConnection:
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError as error:
        raise DownloadError(f"not a usable address: {url!r}: {error}") from None
    if parts.scheme not in ("http", "https") or not host:
        raise DownloadError(f"not an http address: {url!r}")
    wait = patience.next_wait()
    connection: http.client.HTTPConnection
    if parts.scheme == "https":
        connection = http.client.HTTPSConnection(host, port, timeout=wait, context=tls)
    else:
        connection = http.client.HTTPConnection(host, port, timeout=wait)

    def patient_response(sock: Any, *args: Any, **options: Any) -> http.client.HTTPResponse:
        stream: Any = _PatientStream(sock, patience)
        return http.client.HTTPResponse(stream, *args, **options)

    connection.response_class = patient_response  # type: ignore[assignment]
    return connection


def _ask(
    connection: http.client.HTTPConnection, url: str, headers: Mapping[str, str]
) -> http.client.HTTPResponse:
    parts = urlsplit(url)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    connection.request("GET", path, headers={**headers, "Connection": "close"})
    return connection.getresponse()


def _follow(url: str, location: str | None, headers: dict[str, str]) -> tuple[str, dict[str, str]]:
    if not location:
        raise DownloadError(f"{url}: a redirect without an address")
    try:
        # Servers send spaces and letters outside ASCII here; a request line cannot hold them.
        new = urljoin(url, quote(location, safe=string.punctuation, encoding="latin-1"))
        old_parts, new_parts = urlsplit(url), urlsplit(new)
    except ValueError as error:
        raise DownloadError(f"{url}: redirected to {location!r}: {error}") from None
    if old_parts.scheme == "https" and new_parts.scheme != "https":
        raise DownloadError(f"{url}: redirected from https to {new_parts.scheme}")
    if old_parts[:2] != new_parts[:2]:
        headers = {name: v for name, v in headers.items() if name.lower() in _HARMLESS}
    return new, headers


def _store(
    url: str,
    response: http.client.HTTPResponse,
    target: Path,
    max_bytes: int,
    block: int,
    patience: _Patience,
) -> Download:
    declared = response.length  # None when the server does not say
    if declared is not None and declared > max_bytes:
        raise DownloadTooLarge(f"{url}: {declared} bytes declared, {max_bytes} allowed")
    digest, size = hashlib.sha256(), 0
    partial = target.with_name(f".{secrets.token_hex(8)}.part")
    try:
        with open(partial, "xb") as output:
            while declared is None or size < declared:
                with _network(url, patience):
                    patience.next_wait()
                    piece = response.read1(min(block, max_bytes - size + 1))
                if not piece:
                    break
                size += len(piece)
                if size > max_bytes:
                    raise DownloadTooLarge(f"{url}: more than {max_bytes} bytes")
                digest.update(piece)
                output.write(piece)
        if declared is not None and size != declared:
            raise DownloadError(f"{url}: cut after {size} of {declared} bytes")
        os.replace(partial, target)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    kind = response.headers.get("Content-Type")
    return Download(target, size, digest.hexdigest(), url, kind)
