"""Split cases into tuning and test sets so that relatives stay together.

A test set made of rephrased, translated or shortened copies of tuning cases measures memory and
not skill. A random split separates such copies as if they had nothing to do with each other. Here
the split depends only on a digest of the *root*: the original that a case was made from. All
variants of one root land on the same side, on every machine, and stay there when cases are added.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable, Mapping

#: Most cases to tune on, the rest to test with.
DEFAULT_SHARES = {"tune": 0.8, "test": 0.2}


def assign_split(root: str, shares: Mapping[str, float] = DEFAULT_SHARES, *, salt: str = "") -> str:
    """The name of the split for every case that was made from ``root``.

    ``root`` identifies the original: its id, or its text if it has none. ``shares`` maps names to
    parts of one, in a fixed order. Of many roots each split gets about its share; a few roots can
    be far off. ``salt`` gives another, independent split of the same cases.

    When shares are changed, roots move only between neighbours whose border moved. Raises
    ``TypeError`` if the root is not a string, ``ValueError`` if it is empty or the shares are not
    positive and do not add up to one.
    """
    if not isinstance(root, str):
        raise TypeError(f"a root is a string, not {type(root).__name__}: 1 and '1' must not differ")
    if not root:
        raise ValueError("a case without a root cannot be split: give it one of its own")
    if not shares or not all(share > 0 for share in shares.values()):
        raise ValueError("shares must be above 0")
    if not math.isclose(math.fsum(shares.values()), 1):
        raise ValueError(f"the shares add up to {math.fsum(shares.values()):g} instead of 1")
    text = f"{len(salt)}:{salt}{root}".encode("utf-8", "surrogatepass")
    place = int.from_bytes(hashlib.blake2b(text, digest_size=8).digest(), "big") / 2**64
    border = 0.0
    for name, share in shares.items():
        border += share
        if place < border:
            return name
    return name  # the borders add up to a little less than one


def split_leaks(assigned: Iterable[tuple[str, str]]) -> dict[str, tuple[str, ...]]:
    """The roots that are in more than one split, each with its splits. Empty is good.

    ``assigned`` holds (root, split) for every case. Use it on splits from any source, also on
    files that somebody has edited.
    """
    found: dict[str, dict[str, None]] = {}
    for root, split in assigned:
        found.setdefault(root, {})[split] = None
    return {root: tuple(sorted(splits)) for root, splits in found.items() if len(splits) > 1}
