"""One open transaction, one statement that waits for it, and one that sleeps. For the example,
the benchmark and the tests."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from velopt.database.session_samples.baseline import Totals

UPDATE = "UPDATE account SET balance = balance + 1 WHERE id = %s"
SLEEP = "SELECT pg_sleep(%s)"
_PATIENCE = 20.0


def prepare(connection: Any) -> None:
    connection.execute("CREATE TABLE account (id int PRIMARY KEY, balance int)")
    connection.execute("INSERT INTO account VALUES (1, 0)")


def run(connect: Callable[[str], Any], seconds: float, totals: Totals | None = None) -> int:
    """For ``seconds``: a transaction stays open, another waits for it, a third sleeps.

    ``connect`` takes an application name. Returns the balance afterwards, which grew by two.
    """
    totals = totals or Totals()
    holder, waiter, sleeper = (connect(name) for name in ("holder", "waiter", "sleeper"))
    try:
        with holder.transaction():
            totals.execute(holder, UPDATE, (1,))
            threads = [
                threading.Thread(target=totals.execute, args=(waiter, UPDATE, (1,))),
                threading.Thread(target=totals.execute, args=(sleeper, SLEEP, (seconds,))),
            ]
            for thread in threads:
                thread.start()
            time.sleep(seconds)  # the program does something else, with the row still locked
        for thread in threads:
            thread.join(_PATIENCE)
        ((balance,),) = holder.execute("SELECT balance FROM account").fetchall()
        return int(balance)
    finally:
        for connection in (holder, waiter, sleeper):
            connection.close()
