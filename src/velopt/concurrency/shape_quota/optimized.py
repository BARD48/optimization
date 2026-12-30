"""Give every shape of address its own small share of an exploration.

A calendar with a link to the next month, or a list with endless filter values, makes addresses
that differ only in a number. One budget for everything is soon spent on them. Here an address is
reduced to its shape (numbers, identifiers and parameter values replaced) and each shape may be
admitted a limited number of times. Depth and repeated path segments have limits too, which stops
links that keep adding the same folder.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from urllib.parse import parse_qsl, urlsplit

_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_HEX = re.compile(r"(?=[0-9a-fA-F]*\d)[0-9a-fA-F]{12,}")
_DIGITS = re.compile(r"\d+")


def shape_of(address: str) -> str:
    """The address with its variable parts replaced. Deterministic, and never raises for text.

    In the path, identifiers become ``{id}`` and each run of digits ``{n}``. A query keeps the
    names of its parameters, sorted and without values. The fragment is dropped.
    """
    try:
        parts = urlsplit(address)
    except ValueError:
        return _DIGITS.sub("{n}", address)
    segments = [
        "{id}" if _UUID.fullmatch(s) or _HEX.fullmatch(s) else _DIGITS.sub("{n}", s)
        for s in parts.path.split("/")
    ]
    names = sorted({name for name, _ in parse_qsl(parts.query, keep_blank_values=True)})
    query = "?" + "&".join(_DIGITS.sub("{n}", name) for name in names) if names else ""
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{'/'.join(segments)}{query}"


@dataclass(frozen=True)
class Verdict:
    """``reason`` is ``None`` for an admitted address, else ``depth``, ``repeated segment``,
    ``shape quota`` or ``budget``."""

    allowed: bool
    shape: str
    reason: str | None = None


class ShapeQuota:
    """Admits at most ``per_shape`` addresses of a shape and ``total`` addresses altogether.

    ``max_depth`` limits the number of path segments, ``max_repeats`` how often one segment may
    occur in a path. At most ``max_shapes`` shapes are counted by name; every later new shape
    shares one common allowance of ``per_shape``, so a source of endless new shapes is bounded
    too. A refused address costs nothing. The same address asked twice counts twice: remove
    duplicates first. Thread-safe.
    """

    def __init__(
        self,
        per_shape: int,
        *,
        total: int | None = None,
        max_depth: int = 16,
        max_repeats: int = 3,
        max_shapes: int = 10_000,
        shape: Callable[[str], str] = shape_of,
    ) -> None:
        for name, value in (
            ("per_shape", per_shape),
            ("max_depth", max_depth),
            ("max_repeats", max_repeats),
            ("max_shapes", max_shapes),
            ("total", 1 if total is None else total),
        ):
            if value < 1:
                raise ValueError(f"{name} must be at least 1")
        self._per_shape = per_shape
        self._total = total
        self._max_depth = max_depth
        self._max_repeats = max_repeats
        self._max_shapes = max_shapes
        self._shape = shape
        self._counts: dict[str, int] = {}
        self._overflow = 0
        self._admitted = 0
        self._lock = Lock()

    @property
    def admitted(self) -> int:
        return self._admitted

    @property
    def shapes(self) -> int:
        return len(self._counts)

    def admit(self, address: str) -> Verdict:
        """Say whether to visit ``address``, and count it if so."""
        shape = self._shape(address)
        try:
            path = urlsplit(address).path
        except ValueError:
            path = address
        segments = [segment for segment in path.split("/") if segment]
        if len(segments) > self._max_depth:
            return Verdict(False, shape, "depth")
        if segments and max(Counter(segments).values()) > self._max_repeats:
            return Verdict(False, shape, "repeated segment")
        with self._lock:
            if self._total is not None and self._admitted >= self._total:
                return Verdict(False, shape, "budget")
            known = shape in self._counts
            shared = not known and len(self._counts) >= self._max_shapes
            used = self._overflow if shared else self._counts.get(shape, 0)
            if used >= self._per_shape:
                return Verdict(False, shape, "shape quota")
            if shared:
                self._overflow += 1
            else:
                self._counts[shape] = used + 1
            self._admitted += 1
        return Verdict(True, shape)
