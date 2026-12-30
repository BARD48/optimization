"""The usual way: open the address, read everything, then see how much it was."""

from __future__ import annotations

import hashlib
import os
import urllib.request
from pathlib import Path

from velopt.io.bounded_download.optimized import Download, DownloadError, DownloadTooLarge


def download(
    url: str, target: str | os.PathLike[str], *, max_bytes: int, timeout: float = 15.0
) -> Download:
    """``timeout`` bounds each read. Neither the size nor the whole duration has a limit."""
    path = Path(target)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            data = response.read()
            final, kind = response.url, response.headers.get("Content-Type")
    except OSError as error:
        raise DownloadError(f"{url}: {error}") from error
    if len(data) > max_bytes:
        raise DownloadTooLarge(f"{url}: more than {max_bytes} bytes")
    path.write_bytes(data)
    return Download(path, len(data), hashlib.sha256(data).hexdigest(), final, kind)
