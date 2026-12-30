"""Orders that send a mail. Some of them fail after the mail was asked for."""

from __future__ import annotations

import contextlib
import random
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from velopt.bench import Suite, Variant
from velopt.reliability.after_commit.baseline import EffectInside
from velopt.reliability.after_commit.optimized import AfterCommit


class OutOfStock(Exception):
    pass


@dataclass(frozen=True)
class Shop:
    rows: list[int]
    mails: list[int]


def _serve(
    make: Callable[[Callable[[str], object]], EffectInside | AfterCommit],
) -> Callable[[list[bool]], Shop]:
    def run(orders: list[bool]) -> Shop:
        mails: list[int] = []
        with contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            db.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY)")
            work = make(db.execute)
            for number, in_stock in enumerate(orders):
                with contextlib.suppress(OutOfStock), work.atomic():
                    db.execute("INSERT INTO orders VALUES (?)", (number,))
                    work.on_commit(partial(mails.append, number))
                    if not in_stock:
                        raise OutOfStock
            rows = [number for (number,) in db.execute("SELECT id FROM orders ORDER BY id")]
        return Shop(rows, mails)

    return run


def _orders(count: int) -> list[bool]:
    pick = random.Random(count)
    return [pick.random() < 0.9 for _ in range(count)]


def _same_orders(expected: Shop, result: Shop) -> bool:
    """The same rows, and the mails of these rows in the same order."""
    kept = set(expected.rows)
    return (
        expected.rows == result.rows
        and [[number for number in shop.mails if number in kept] for shop in (expected, result)]
        == [expected.rows] * 2
    )


SUITE = Suite(
    technique="reliability.after_commit",
    variants=(
        Variant("effect inside", _serve(EffectInside)),
        Variant("after the commit", _serve(AfterCommit)),
    ),
    datasets={
        "small": lambda: _orders(500),
        "medium": lambda: _orders(5_000),
        "large": lambda: _orders(30_000),
    },
    equivalent=_same_orders,
    observe=lambda shop: {
        "orders": len(shop.rows),
        "mails_without_order": len(shop.mails) - len(shop.rows),
    },
    time_is_secondary=True,
)
