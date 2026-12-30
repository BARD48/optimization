"""The usual way: a random number for each item."""

from __future__ import annotations

import random
from collections.abc import Iterable, Iterator


class RandomSampler:
    """Keeps about ``share`` of all ids, others in every run unless a seed is given.

    With a ``seed``, the same ids in the same order give the same sample.
    """

    def __init__(self, share: float, *, seed: int | None = None) -> None:
        self._share = share
        self._random = random.Random(seed)

    def keeps(self, identity: object) -> bool:
        return self._random.random() < self._share

    def pick(self, identities: Iterable[object]) -> Iterator[object]:
        return (identity for identity in identities if self.keeps(identity))
