"""Choose a sample by the digest of each id instead of by chance.

A random number for each item makes another sample in every run, and a sample of 5 % shares only by
chance anything with one of 1 %. The digest of an id is as evenly spread as a random number, but it
belongs to the id. Every id whose digest lies below a threshold is in the sample, so a higher
threshold only ever adds ids.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Iterator

Id = str | bytes | int

_BITS = 64


class NestedSampler:
    """Keeps about ``share`` of all ids, always the same ones.

    For one ``salt``, the sample of a larger share contains that of a smaller one. Samples of
    different salts are independent of each other. 0 keeps nothing and 1 everything, exactly. Has
    no state that changes, so it is safe to use from several threads.
    """

    def __init__(self, share: float, *, salt: str = "") -> None:
        if not 0 <= share <= 1:
            raise ValueError("share must be between 0 and 1")
        self.share = share
        self.salt = salt
        self._threshold = int(share * 2**_BITS)
        name = salt.encode("utf-8", "surrogatepass")
        # The length keeps the salt apart from what follows it.
        self._start = hashlib.blake2b(b"%d:" % len(name) + name, digest_size=_BITS // 8)

    def keeps(self, identity: Id) -> bool:
        """Whether this id is in the sample.

        ``1``, ``"1"`` and ``b"1"`` are three different ids. Raises ``TypeError`` for any other
        type, ``bool`` included: a value without a stable form would not give a stable sample.
        """
        digest = self._start.copy()
        digest.update(_form(identity))
        return int.from_bytes(digest.digest(), "big") < self._threshold

    def pick(self, identities: Iterable[Id]) -> Iterator[Id]:
        """Those that are in the sample, one after the other, in their order."""
        return (identity for identity in identities if self.keeps(identity))


def in_sample(identity: Id, share: float, *, salt: str = "") -> bool:
    """Whether ``identity`` is in the sample of this ``share`` and ``salt``.

    The same as ``NestedSampler(share, salt=salt).keeps(identity)``, which is quicker for many ids.
    """
    return NestedSampler(share, salt=salt).keeps(identity)


def _form(identity: Id) -> bytes:
    if isinstance(identity, str):
        return b"s" + identity.encode("utf-8", "surrogatepass")
    if isinstance(identity, bytes):
        return b"b" + identity
    if isinstance(identity, int) and not isinstance(identity, bool):
        return b"i%d" % identity
    raise TypeError(f"an id is a str, bytes or int, not {type(identity).__name__}")
