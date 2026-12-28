"""A sparse linear model in two typed arrays, without an array library.

A feature is a string. The model keeps an 8 byte hash of each feature and its weight, sorted by
hash, and finds a weight by binary search. In a file, the two arrays are written as they are.
"""

from __future__ import annotations

import math
import struct
import sys
import zlib
from array import array
from bisect import bisect_left
from collections.abc import Iterable, Mapping
from hashlib import blake2b

_MAGIC = b"VSLM"
_VERSION = 1
_HEADER = struct.Struct("<4sHxxdQ")  # magic, version, bias, number of weights
_CHECKSUM = struct.Struct("<I")


class SparseModelError(ValueError):
    """The bytes are not a complete model of a version this module can read."""


def _hash(feature: str) -> int:
    """The same number in every process and on every machine, unlike ``hash()``."""
    return int.from_bytes(blake2b(feature.encode(), digest_size=8).digest(), "little")


def _little_endian(values: array[int] | array[float]) -> bytes:
    if sys.byteorder == "big":
        values = values[:]
        values.byteswap()
    return values.tobytes()


class SparseLinear:
    """``score(features) = bias + sum(weight * value)``; decides yes if the score is above 0.

    Features the model does not know count nothing. Does not change after it is built; threads
    may share it.
    """

    __slots__ = ("_keys", "_weights", "bias")

    def __init__(self, bias: float, keys: array[int], weights: array[float]) -> None:
        """Use :meth:`from_weights` or :meth:`from_bytes`. ``keys`` must be sorted."""
        self.bias = bias
        self._keys = keys
        self._weights = weights

    @classmethod
    def from_weights(cls, weights: Mapping[str, float], bias: float = 0.0) -> SparseLinear:
        """Build a model from trained weights. Weights of zero are left out.

        Raises ``ValueError`` for a number that is not finite, and in the very unlikely case that
        two features have the same hash.
        """
        if not all(map(math.isfinite, (bias, *weights.values()))):
            raise ValueError("the bias and all weights must be finite numbers")
        by_hash = {_hash(feature): weight for feature, weight in weights.items()}
        if len(by_hash) != len(weights):
            raise ValueError("two features have the same hash; rename one of them")
        kept = sorted((key, weight) for key, weight in by_hash.items() if weight)
        return cls(
            float(bias),
            array("Q", (key for key, _ in kept)),
            array("d", (weight for _, weight in kept)),
        )

    def __len__(self) -> int:
        """The number of weights."""
        return len(self._keys)

    def score(self, features: Mapping[str, float] | Iterable[str]) -> float:
        """The score of a set of features: names with values, or names alone, counted as 1 each."""
        pairs = features.items() if isinstance(features, Mapping) else ((f, 1.0) for f in features)
        keys, weights, size = self._keys, self._weights, len(self._keys)
        total = self.bias
        for feature, value in pairs:
            key = _hash(feature)
            place = bisect_left(keys, key)
            if place < size and keys[place] == key:
                total += weights[place] * value
        return total

    def decide(self, features: Mapping[str, float] | Iterable[str]) -> bool:
        """Whether the score is above 0."""
        return self.score(features) > 0

    def to_bytes(self) -> bytes:
        """The model as bytes: a header, 16 bytes per weight, and a checksum."""
        body = b"".join(
            (
                _HEADER.pack(_MAGIC, _VERSION, self.bias, len(self._keys)),
                _little_endian(self._keys),
                _little_endian(self._weights),
            )
        )
        return body + _CHECKSUM.pack(zlib.crc32(body))

    @classmethod
    def from_bytes(cls, data: bytes) -> SparseLinear:
        """Read what :meth:`to_bytes` wrote.

        Raises :class:`SparseModelError` for other data, another version, and a model that is cut
        off or damaged. The checksum finds accidents, not forgery.
        """
        view = memoryview(data)
        if len(view) < _HEADER.size + _CHECKSUM.size or view[:4] != _MAGIC:
            raise SparseModelError("this is not a sparse linear model")
        _, version, bias, count = _HEADER.unpack_from(view)
        if version != _VERSION:
            raise SparseModelError(f"version {version} is not supported, only {_VERSION}")
        middle, end = _HEADER.size + 8 * count, _HEADER.size + 16 * count
        if len(view) != end + _CHECKSUM.size:
            raise SparseModelError(
                f"a model with {count} weights has {end + _CHECKSUM.size} bytes, not {len(view)}"
            )
        if _CHECKSUM.unpack_from(view, end)[0] != zlib.crc32(view[:end]):
            raise SparseModelError("the checksum is wrong: the model is damaged")
        keys, weights = array("Q"), array("d")
        keys.frombytes(view[_HEADER.size : middle])
        weights.frombytes(view[middle:end])
        if sys.byteorder == "big":
            keys.byteswap()
            weights.byteswap()
        return cls(bias, keys, weights)
