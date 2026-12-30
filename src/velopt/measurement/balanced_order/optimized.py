"""Orders for comparing several variants, in which nobody always follows the same neighbour.

A variant leaves traces for the next one: a warm cache, a hot processor, a heap that has grown. If
the variants are only rotated (A B C D, B C D A, ...), B follows A almost every time and pays for
it alone. E. J. Williams found orders (1949) in which each variant stands equally often in each
place and comes equally often right after each other one, so that all bear the same.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")


def balanced_orders(variants: Sequence[T]) -> list[tuple[T, ...]]:
    """Orders to run one after the other, each of them holding every variant once.

    For an even number n of variants these are n orders: each variant is once in each place and
    once right after each other variant. For an odd n they are 2n orders, and everything happens
    twice, because n orders cannot do it. Use all of them, or the balance is lost; to run more,
    repeat the whole list. The result is always the same for the same input.
    """
    count = len(variants)
    if count == 0:
        raise ValueError("at least one variant")
    if count == 1:
        return [(variants[0],)]
    # 0, 1, n-1, 2, n-2, ...: every step from one number to the next is a different one, modulo n.
    zigzag = [0] + [
        step // 2 + 1 if step % 2 == 0 else count - step // 2 - 1 for step in range(count - 1)
    ]
    orders = [[(place + shift) % count for place in zigzag] for shift in range(count)]
    if count % 2:
        orders += [order[::-1] for order in orders]
    return [tuple(variants[place] for place in order) for order in orders]
