"""Sorted (id, field) pairs in one array of 64 bit integers.

The id takes the high bits and the field the low ones. Packed that way, the integers sort exactly
as the pairs do, so binary search works on the array itself.
"""

from __future__ import annotations

from array import array
from bisect import bisect_left
from collections.abc import Iterable, Iterator, Sequence
from typing import overload

Pair = tuple[int, int]


class PackedPostings(Sequence[Pair]):
    """The pairs in ascending order, duplicates included. Eight bytes for each.

    ``field_bits`` is the room for the second number; the id has the other ``64 - field_bits``.
    A number outside its room raises ``ValueError`` at build: nothing is ever cut off. The pairs
    may come in any order; sorted input is taken over without a second copy.

    Read-only after it is built, so it can be shared between threads.
    """

    __slots__ = ("_bits", "_mask", "_packed")

    def __init__(self, pairs: Iterable[Pair], *, field_bits: int = 16) -> None:
        if not 1 <= field_bits <= 63:
            raise ValueError("field_bits must be between 1 and 63")
        self._bits = field_bits
        self._mask = (1 << field_bits) - 1
        largest = (1 << (64 - field_bits)) - 1
        packed, before, in_order = array("Q"), 0, True
        for position, (key, field) in enumerate(pairs):
            if not (0 <= key <= largest and 0 <= field <= self._mask):
                raise ValueError(
                    f"pair {position} is ({key}, {field}); "
                    f"the limits are 0..{largest} and 0..{self._mask}"
                )
            value = key << field_bits | field
            in_order = in_order and before <= value
            before = value
            packed.append(value)
        self._packed = packed if in_order else array("Q", sorted(packed))

    def __len__(self) -> int:
        return len(self._packed)

    def __iter__(self) -> Iterator[Pair]:
        bits, mask = self._bits, self._mask
        return ((value >> bits, value & mask) for value in self._packed)

    @overload
    def __getitem__(self, position: int) -> Pair: ...
    @overload
    def __getitem__(self, position: slice) -> list[Pair]: ...
    def __getitem__(self, position: int | slice) -> Pair | list[Pair]:
        if isinstance(position, slice):
            return [(v >> self._bits, v & self._mask) for v in self._packed[position]]
        value = self._packed[position]
        return value >> self._bits, value & self._mask

    def fields(self, key: int) -> list[int]:
        """The fields of every pair with this id, ascending; empty if there is none."""
        if not 0 <= key < 1 << (64 - self._bits):
            return []
        start = bisect_left(self._packed, key << self._bits)
        end = bisect_left(self._packed, (key + 1) << self._bits, start)
        return [value & self._mask for value in self._packed[start:end]]

    def __contains__(self, pair: object) -> bool:
        """Whether this exact pair is there, by binary search."""
        if not isinstance(pair, tuple) or len(pair) != 2:
            return False
        key, field = pair
        if not (isinstance(field, int) and isinstance(key, int) and 0 <= field <= self._mask):
            return False
        value = key << self._bits | field
        at = bisect_left(self._packed, value)
        return at < len(self._packed) and self._packed[at] == value
