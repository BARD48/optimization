"""Pages fetched again with new time stamps and tokens; a few really changed."""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.indexing.normalized_change_key import ChangeKey
from velopt.indexing.normalized_change_key.baseline import raw_changed

_NOISE = re.compile(rb"<!--.*?-->|<[^>]*>", re.DOTALL)
CHUNK = 40  # words per piece that would be embedded or indexed


@dataclass(frozen=True)
class Outcome:
    index: list[str]
    reprocessed: int


def content(raw: bytes) -> str:
    return " ".join(_NOISE.sub(b" ", raw).decode().split())


def _page(body: str, stamp: int) -> bytes:
    return f"<!-- built {stamp} --><main data-token='{stamp * 7919}'>{body}</main>".encode()


def _process(body: str) -> str:
    """Stands for the costly part: parsing, cutting into pieces, embedding."""
    pieces = body.split()
    return "".join(
        hashlib.pbkdf2_hmac("sha256", " ".join(pieces[n : n + CHUNK]).encode(), b"", 500).hex()[:8]
        for n in range(0, len(pieces), CHUNK)
    )


def _fetches(pages: int) -> list[tuple[bytes, bytes]]:
    pick = random.Random(9)
    made = []
    for number in range(pages):
        before = text(120, seed=number)
        after = before + " amended" if pick.random() < 0.1 else before
        made.append((_page(before, number), _page(after, number + 10_000)))
    return made


def _by_bytes(fetches: list[tuple[bytes, bytes]]) -> Outcome:
    index, reprocessed = [], 0
    for first, second in fetches:
        _, stored = raw_changed(first, None)
        result = _process(content(first))
        changed, _ = raw_changed(second, stored)
        if changed:
            result = _process(content(second))
            reprocessed += 1
        index.append(result)
    return Outcome(index, reprocessed)


def _by_content(fetches: list[tuple[bytes, bytes]]) -> Outcome:
    keys = ChangeKey(content, version="1")
    index, reprocessed = [], 0
    for first, second in fetches:
        stored = keys.check(first).key
        result = _process(content(first))
        if keys.check(second, stored).changed:
            result = _process(content(second))
            reprocessed += 1
        index.append(result)
    return Outcome(index, reprocessed)


SUITE = Suite(
    technique="indexing.normalized_change_key",
    variants=(Variant("digest of bytes", _by_bytes), Variant("digest of content", _by_content)),
    datasets={
        "small": lambda: _fetches(20),
        "medium": lambda: _fetches(100),
        "large": lambda: _fetches(300),
    },
    equivalent=lambda expected, result: expected.index == result.index,
    observe=lambda o: {"reprocessed": o.reprocessed},
    notes="the first processing of every page is included in both",
)
