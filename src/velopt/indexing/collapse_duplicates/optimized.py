"""The first k different texts of a ranked list, each with everything that is a copy of it."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from hashlib import blake2b
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class DistinctText(Generic[T]):
    """The best ranked item with this text, and all items that have it, in their order."""

    item: T
    copies: list[T] = field(default_factory=list)  #: ``item`` itself is the first


def _digest(text: str) -> bytes:
    plain = " ".join(unicodedata.normalize("NFC", text).split())
    return blake2b(plain.encode("utf-8", "surrogatepass"), digest_size=16).digest()


def distinct_first_k(
    items: Iterable[T], k: int, *, text: Callable[[T], str]
) -> list[DistinctText[T]]:
    """The first ``k`` items with different texts, in the order given, best first.

    Two texts are the same if they differ in white space only, or in the way an accented letter is
    encoded. One different letter, also an upper case one, makes another text: nothing is guessed.
    The list is read to its end, so that every copy of the chosen texts is found and no source is
    lost, for example for a reference. If there are ``k`` different texts, ``k`` are returned.

    ``text`` is called once for each item. ``ValueError`` for a negative ``k``. No state is kept.
    """
    if k < 0:
        raise ValueError("k must not be negative")
    chosen: dict[bytes, DistinctText[T]] = {}
    for item in items if k else ():
        digest = _digest(text(item))
        found = chosen.get(digest)
        if found is not None:
            found.copies.append(item)
        elif len(chosen) < k:
            chosen[digest] = DistinctText(item, [item])
    return list(chosen.values())
