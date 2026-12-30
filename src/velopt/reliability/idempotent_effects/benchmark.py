"""Payments of which every fifth is delivered twice, booked in a database in memory."""

from __future__ import annotations

import contextlib
import random
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.idempotent_effects import EffectLog
from velopt.reliability.idempotent_effects.baseline import EveryTime

Payment = dict[str, Any]


@dataclass(frozen=True)
class Outcome:
    answers: list[Any]
    booked: int
    ordered: int


def _deliveries(count: int) -> list[Payment]:
    pick = random.Random(count)
    payments = [
        {"id": f"payment-{number}", "account": pick.randrange(50), "cents": pick.randrange(1, 9999)}
        for number in range(count)
    ]
    for again in payments[::5]:
        payments.insert(pick.randrange(payments.index(again) + 1, len(payments) + 1), again)
    return payments


def _book(db: sqlite3.Connection, payment: Payment) -> dict[str, Any]:
    account, cents = payment["account"], payment["cents"]
    db.execute("UPDATE accounts SET cents = cents + ? WHERE id = ?", (cents, account))
    db.execute("INSERT INTO bookings (account, cents) VALUES (?, ?)", (account, cents))
    return {"account": account, "booked": cents}


def _run(open_log: Callable[[sqlite3.Connection], Any]) -> Callable[[list[Payment]], Outcome]:
    def run(deliveries: list[Payment]) -> Outcome:
        with contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            db.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, cents INTEGER)")
            db.execute("CREATE TABLE bookings (account INTEGER, cents INTEGER)")
            db.executemany("INSERT INTO accounts VALUES (?, 0)", ((n,) for n in range(50)))
            log = open_log(db)
            answers = [
                log.once(p["id"], p, lambda db, payment=p: _book(db, payment)) for p in deliveries
            ]
            (booked,) = db.execute("SELECT count(*) FROM bookings").fetchone()
        return Outcome(answers, booked, len({p["id"] for p in deliveries}))

    return run


SUITE = Suite(
    technique="reliability.idempotent_effects",
    variants=(Variant("run every time", _run(EveryTime)), Variant("effect log", _run(EffectLog))),
    datasets={
        "small": lambda: _deliveries(200),
        "medium": lambda: _deliveries(1_000),
        "large": lambda: _deliveries(4_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"payments": outcome.ordered, "booked": outcome.booked},
    time_is_secondary=True,
    notes="in memory, to show the log's own cost; on a disk the commit outweighs it",
)
