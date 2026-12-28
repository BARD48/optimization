"""A change key over what a source says, not over the bytes it happens to arrive in.

A page with a time stamp, a session token or attributes in another order has other bytes on every
fetch, and a digest of them calls it changed every time. Two steps settle it: equal bytes end the
question at once; otherwise the content is extracted and normalised, and its digest decides.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from typing import Any, NamedTuple


class ContentKey(NamedTuple):
    """What to store per item, after it was processed with success. Strings only, so it goes into
    JSON or a table as it is."""

    version: str
    metadata: str
    raw: str
    content: str | None  #: ``None``: the extractor failed


class KeyVerdict(NamedTuple):
    changed: bool
    key: ContentKey
    #: ``new``, ``same bytes``, ``same content``, ``content``, ``metadata``, ``version`` or
    #: ``extractor failed``
    why: str


class ChangeKey:
    """``extract(raw)`` returns the normalised content, as text or bytes. It must keep everything
    that matters: what it drops can change unnoticed. ``version`` names the extractor and its
    settings; change it whenever they change, and every item counts as changed.

    Stateless and thread-safe if ``extract`` is.
    """

    def __init__(self, extract: Callable[[bytes], str | bytes], *, version: str) -> None:
        if not version:
            raise ValueError("a version of the extractor is needed")
        self._extract = extract
        self.version = version

    def check(
        self,
        raw: bytes,
        previous: ContentKey | None = None,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> KeyVerdict:
        """``metadata`` (JSON) holds what matters besides the content, such as title or access
        rules. A failing extractor counts as changed; its exception is not passed on."""
        meta = _digest(json.dumps(metadata or {}, sort_keys=True, allow_nan=False).encode())
        raw_digest = _digest(raw)
        reason = None
        if previous is None:
            reason = "new"
        elif previous.version != self.version:
            reason = "version"
        elif previous.metadata != meta:
            reason = "metadata"
        elif previous.raw == raw_digest:
            return KeyVerdict(False, previous, "same bytes")
        content: str | None = None
        try:
            found = self._extract(raw)
            content = _digest(
                found.encode("utf-8", "surrogatepass") if isinstance(found, str) else found
            )
        except Exception:
            reason = reason or "extractor failed"
        if reason is None:
            assert previous is not None
            reason = "same content" if previous.content == content else "content"
        key = ContentKey(self.version, meta, raw_digest, content)
        return KeyVerdict(reason != "same content", key, reason)


def _digest(data: bytes) -> str:
    return hashlib.blake2b(data, digest_size=16).hexdigest()
