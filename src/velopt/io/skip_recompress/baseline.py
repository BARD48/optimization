"""The usual way: the client library unpacks each answer, and the server packs it again."""

from __future__ import annotations

import gzip
from collections.abc import Iterable, Mapping

from velopt.io.skip_recompress.optimized import Relayed, accepts_encoding


def relay_repacked(
    headers: Mapping[str, str], body: Iterable[bytes], accept_encoding: str | None
) -> Relayed:
    """For bodies packed with gzip or not at all."""
    names = {name.lower(): value for name, value in headers.items()}
    content = b"".join(body)
    if names.pop("content-encoding", "") == "gzip":
        content = gzip.decompress(content)
    names.pop("content-length", None)
    if accepts_encoding(accept_encoding, "gzip"):
        content = gzip.compress(content, 6, mtime=0)
        names["content-encoding"] = "gzip"
    names["vary"] = "Accept-Encoding"
    return Relayed(names, iter([content]), decoded=True)
