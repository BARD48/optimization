"""Decide what can be decided before the download, and check the rest after it.

A list of links usually says a good deal about each file: its name, often its type and size. What
these rule out need not be fetched only to be thrown away. They can be missing or wrong, though, so
they are used in one direction only: to refuse. Whatever is in doubt is downloaded and checked.
"""

from __future__ import annotations

import mimetypes
from collections.abc import Callable, Collection, Iterable, Iterator
from dataclasses import dataclass, replace
from urllib.parse import unquote, urlsplit

#: Types that only say "some bytes".
_VAGUE = frozenset({"application/octet-stream", "binary/octet-stream", "application/unknown"})
#: Endings of programs on a server. They tell who answers, not what the answer is, and newer tables
#: of Python give some of them a type.
_PROGRAMS = (".asp", ".aspx", ".cfm", ".cgi", ".jsp", ".php")


@dataclass(frozen=True)
class Candidate:
    """What is known about a file before it is fetched. Leave out what is not known."""

    url: str
    name: str | None = None
    type: str | None = None
    size: int | None = None


class Selector:
    """Fetches the files of the wanted types up to a size, with as few bytes as possible.

    ``types`` holds media types such as ``application/pdf``, or ``image/*`` for a family.
    ``check``, if given, looks at the content of each download and has the last word on its type.
    ``skipped``, ``asked`` and ``downloaded`` count what happened to the candidates.

    For one thread at a time; the caller's ``get`` and ``head`` do the network work.
    """

    def __init__(
        self,
        types: Collection[str],
        *,
        max_bytes: int,
        check: Callable[[bytes], bool] | None = None,
    ) -> None:
        if not types or isinstance(types, str) or max_bytes < 0:
            raise ValueError("a collection of types and a limit of at least 0 bytes are needed")
        self._types = frozenset(kind.lower() for kind in types)
        self._max_bytes, self._check = max_bytes, check
        # An instance of its own, because the module's functions also read tables of the system.
        self._names = mimetypes.MimeTypes()
        self.skipped = self.asked = self.downloaded = 0

    def refuses(self, candidate: Candidate) -> str | None:
        """The reason why this file is certainly not wanted, or ``None`` if it may be.

        The name and the declared type must agree on it; when one of them speaks for the file, the
        file stays in.
        """
        if candidate.size is not None and candidate.size > self._max_bytes:
            return f"{candidate.size} bytes"
        kinds = [kind for kind in (_specific(candidate.type), self._by_name(candidate)) if kind]
        if kinds and not any(map(self._wanted, kinds)):
            return kinds[0]
        return None

    def accepts(self, candidate: Candidate, declared: str | None, body: bytes) -> bool:
        """The final check, on what was really received."""
        if len(body) > self._max_bytes:
            return False
        if self._check is not None:
            return self._check(body)
        kind = _specific(declared) or self._by_name(candidate)
        return kind is not None and self._wanted(kind)

    def select(
        self,
        candidates: Iterable[Candidate],
        get: Callable[[str], tuple[str | None, bytes]],
        head: Callable[[str], tuple[str | None, int | None]] | None = None,
    ) -> Iterator[tuple[Candidate, bytes]]:
        """Yield the accepted files in order, each with its content.

        ``get(url)`` returns the declared type and the body. ``head(url)`` returns type and size
        without the body; it is asked only when one of the two is still unknown. If it fails, the
        file is in doubt and is downloaded. Errors of ``get`` are passed on.
        """
        for candidate in candidates:
            if self._ruled_out(candidate, head):
                self.skipped += 1
                continue
            self.downloaded += 1
            declared, body = get(candidate.url)
            if self.accepts(candidate, declared, body):
                yield candidate, body

    def _ruled_out(
        self,
        candidate: Candidate,
        head: Callable[[str], tuple[str | None, int | None]] | None,
    ) -> bool:
        if self.refuses(candidate):
            return True
        kind = _specific(candidate.type) or self._by_name(candidate)
        if head is None or (kind and candidate.size is not None):
            return False
        self.asked += 1
        try:
            declared, size = head(candidate.url)
        except Exception:  # many servers do not support HEAD; that says nothing about the file
            return False
        better = replace(
            candidate,
            type=_specific(declared) or candidate.type,
            size=candidate.size if size is None else size,
        )
        return self.refuses(better) is not None

    def _wanted(self, kind: str) -> bool:
        return kind in self._types or f"{kind.partition('/')[0]}/*" in self._types

    def _by_name(self, candidate: Candidate) -> str | None:
        name = candidate.name or unquote(urlsplit(candidate.url).path)
        if name.lower().endswith(_PROGRAMS):
            return None
        kind, packing = self._names.guess_type(name.rpartition("/")[2])
        return None if packing else kind


def _specific(declared: str | None) -> str | None:
    """The bare media type in lower case, or ``None`` when it says nothing."""
    kind = (declared or "").partition(";")[0].strip().lower()
    return kind if "/" in kind and kind not in _VAGUE else None
