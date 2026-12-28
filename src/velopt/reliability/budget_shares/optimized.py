"""Divides a daily budget among kinds of traffic, so that none can use up what others need.

One pool belongs to whoever comes first, and at night that is the bulk job or a test that loops.
Here every kind of traffic has a share of its own. What the shares leave over is a reserve for final
steps: the last call of a request, without which everything before it was in vain.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, suppress
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Self

_KEEP_DAYS = 31


class ShareSpent(RuntimeError):
    """Not enough is left for this charge, and nothing was charged. ``resets_at`` is in UTC."""

    def __init__(self, kind: str, amount: int, left: int, resets_at: datetime) -> None:
        super().__init__(
            f"{kind!r} asked for {amount} and has {left} left until {resets_at:%c} UTC"
        )
        self.kind, self.amount, self.left, self.resets_at = kind, amount, left, resets_at


class Charge:
    """What was taken from the budget. Give it back with :meth:`refund` if it was not used."""

    def __init__(
        self, budget: SharedBudget, kind: str, day: str, from_share: int, from_reserve: int
    ) -> None:
        self._budget, self._day = budget, day
        self.kind, self.from_share, self.from_reserve = kind, from_share, from_reserve
        self.refunded = False

    @property
    def amount(self) -> int:
        return self.from_share + self.from_reserve

    def refund(self) -> bool:
        """Give everything back to the day it was taken from. Only the first call has an effect."""
        return self._budget._refund(self)


class SharedBudget:
    """``total`` units for each day, kept in an SQLite file that several processes may share.

    ``shares`` gives units to each kind of traffic. They may add up to less than ``total``; the
    rest is the reserve, which only charges with ``final=True`` can use, after their own share. From
    ``release_at`` on, by the clock on the wall in ``zone``, any kind may also use what is left of
    the other shares, but still not the reserve. The day begins at midnight in ``zone``.

    ``clock`` returns the present time with a zone. Charges are atomic across threads and
    processes. ``path`` may be ``":memory:"`` for a budget of this object alone. All methods raise
    ``sqlite3.Error`` if the file cannot be used for ``timeout`` seconds.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        total: int,
        shares: Mapping[str, int],
        name: str = "daily",
        zone: tzinfo = UTC,
        release_at: time | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        timeout: float = 5.0,
    ) -> None:
        if total < 1 or any(share < 0 for share in shares.values()):
            raise ValueError("total must be at least 1 and no share negative")
        if sum(shares.values()) > total:
            raise ValueError(f"the shares add up to more than the total of {total}")
        self._shares, self._reserve = dict(shares), total - sum(shares.values())
        self._name, self._zone, self._release_at, self._clock = name, zone, release_at, clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(
            path, timeout=timeout, isolation_level=None, check_same_thread=False
        )
        with suppress(sqlite3.OperationalError):  # another process does the same just now
            self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS budget_spent (budget TEXT NOT NULL, day TEXT NOT NULL,"
            " kind TEXT NOT NULL, share INTEGER NOT NULL, reserve INTEGER NOT NULL,"
            " PRIMARY KEY (budget, day, kind)) WITHOUT ROWID"
        )

    def spend(self, kind: str, amount: int = 1, *, final: bool = False) -> Charge:
        """Take ``amount`` units for ``kind`` before using them, or raise :class:`ShareSpent`.

        All of it is granted or nothing. ``final=True`` is for a step without which the request
        fails; whoever sets it on ordinary steps empties the reserve for everybody.
        """
        if amount < 1:
            raise ValueError("amount must be at least 1")
        with self._transaction():
            day, released = self._today()
            share_left, reserve_left = self._left(kind, day.isoformat(), released)
            left = share_left + (reserve_left if final else 0)
            if amount > left:
                midnight = datetime.combine(day + timedelta(days=1), time.min, self._zone)
                raise ShareSpent(kind, amount, left, midnight.astimezone(UTC))
            from_share = min(amount, share_left)
            charge = Charge(self, kind, day.isoformat(), from_share, amount - from_share)
            self._db.execute(
                "INSERT INTO budget_spent VALUES (?, ?, ?, ?, ?) ON CONFLICT DO UPDATE"
                " SET share = share + excluded.share, reserve = reserve + excluded.reserve",
                (self._name, charge._day, kind, charge.from_share, charge.from_reserve),
            )
            self._db.execute(
                "DELETE FROM budget_spent WHERE budget = ? AND day < ?",
                (self._name, (day - timedelta(days=_KEEP_DAYS)).isoformat()),
            )
        return charge

    @contextmanager
    def charged(self, kind: str, amount: int = 1, *, final: bool = False) -> Iterator[Charge]:
        """Spend for the block, and refund if it ends with an exception or a cancellation.

        Use it for calls that cost nothing when they fail. For others, use :meth:`spend`.
        """
        charge = self.spend(kind, amount, final=final)
        try:
            yield charge
        except BaseException:
            charge.refund()
            raise

    def left(self, kind: str, *, final: bool = False) -> int:
        """What a charge could take now. Another process may be quicker than you."""
        with self._transaction():
            day, released = self._today()
            share_left, reserve_left = self._left(kind, day.isoformat(), released)
        return share_left + (reserve_left if final else 0)

    def spent_today(self) -> dict[str, int]:
        """Units spent today by each kind, with those from the reserve."""
        with self._transaction():
            rows = self._db.execute(
                "SELECT kind, share + reserve FROM budget_spent WHERE budget = ? AND day = ?",
                (self._name, self._today()[0].isoformat()),
            ).fetchall()
        return dict.fromkeys(self._shares, 0) | dict(rows)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _refund(self, charge: Charge) -> bool:
        with self._transaction():
            if charge.refunded:
                return False
            self._db.execute(
                "UPDATE budget_spent SET share = share - ?, reserve = reserve - ?"
                " WHERE budget = ? AND day = ? AND kind = ?",
                (charge.from_share, charge.from_reserve, self._name, charge._day, charge.kind),
            )
            charge.refunded = True
            return True

    def _today(self) -> tuple[date, bool]:
        moment = self._clock()
        if moment.utcoffset() is None:
            raise ValueError("the clock must return a time with a zone")
        local = moment.astimezone(self._zone)
        return local.date(), self._release_at is not None and local.time() >= self._release_at

    def _left(self, kind: str, day: str, released: bool) -> tuple[int, int]:
        """What is left of the share (of all shares once they are released) and of the reserve."""
        if kind not in self._shares:
            raise ValueError(f"{kind!r} has no share; the kinds are {', '.join(self._shares)}")
        own, all_shares, reserve = self._db.execute(
            "SELECT coalesce(sum(share) FILTER (WHERE kind = ?), 0), coalesce(sum(share), 0),"
            " coalesce(sum(reserve), 0) FROM budget_spent WHERE budget = ? AND day = ?",
            (kind, self._name, day),
        ).fetchone()
        # Below 0 if the budget was made smaller during the day, or others used a released share.
        left = sum(self._shares.values()) - all_shares
        if not released:
            left = min(left, self._shares[kind] - own)
        return max(0, left), max(0, self._reserve - reserve)

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")
