"""Switches the mode of several processes and knows when the last one has followed.

A flag that says "read-only" or "new format" is one thing, processes that act on it are another.
Here every process reports the mode it really serves, together with a sign of life, and the one who
switches waits for all of them before doing what the old mode would not survive.
"""

from __future__ import annotations

import os
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass


class NotAcknowledged(TimeoutError):
    """The time is over and the processes in ``missing`` have not confirmed the mode."""

    def __init__(self, mode: str, missing: tuple[str, ...]) -> None:
        super().__init__(f"mode {mode!r} is not confirmed by: {', '.join(missing)}")
        self.mode, self.missing = mode, missing


class ModeReplaced(RuntimeError):
    """Somebody asked for another mode while you waited for this one."""


class OutOfTouch(RuntimeError):
    """This process has not reported for too long: others may have gone on without it."""


@dataclass(frozen=True)
class ModeAgreement:
    """Who confirmed the mode, and who was left out because there was no sign of life."""

    confirmed: tuple[str, ...]
    silent: tuple[str, ...]


class ModeSwitch:
    """The wanted mode called ``name``, kept in an SQLite file that all processes can open.

    ``default`` is the mode before anybody has asked for one. A process without a sign of life for
    ``lifetime`` seconds counts as dead. All processes need the same ``lifetime`` and the same
    clock, that of one machine. Methods are thread-safe and raise ``sqlite3.Error`` if the file
    cannot be used for ``timeout`` seconds.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        default: str,
        name: str = "mode",
        lifetime: float = 15.0,
        clock: Callable[[], float] = time.time,
        timeout: float = 5.0,
    ) -> None:
        if lifetime <= 0:
            raise ValueError("lifetime must be above 0")
        self.name, self.lifetime, self.clock = name, lifetime, clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(
            path, timeout=timeout, isolation_level=None, check_same_thread=False
        )
        with suppress(sqlite3.OperationalError):  # another process does the same just now
            self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS mode_wanted"
            " (name TEXT PRIMARY KEY, mode TEXT NOT NULL, revision INTEGER NOT NULL)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS mode_member (name TEXT NOT NULL, who TEXT NOT NULL,"
            " revision INTEGER NOT NULL, seen REAL NOT NULL, PRIMARY KEY (name, who))"
        )
        self._db.execute("INSERT OR IGNORE INTO mode_wanted VALUES (?, ?, 1)", (name, default))

    def ask(self, mode: str) -> int:
        """Make ``mode`` the wanted one, and return the number of this wish for :meth:`wait`.

        Nothing is new if it is wanted already. Processes that join from now on start with it.
        """
        with self._transaction():
            wanted, revision = self._wanted()
            if mode != wanted:
                revision += 1
                self._db.execute(
                    "UPDATE mode_wanted SET mode = ?, revision = ? WHERE name = ?",
                    (mode, revision, self.name),
                )
            self._db.execute(
                "DELETE FROM mode_member WHERE name = ? AND seen < ?",
                (self.name, self.clock() - 100 * self.lifetime),
            )
            return revision

    def wanted(self) -> str:
        with self._transaction():
            return self._wanted()[0]

    def wait(
        self,
        revision: int,
        *,
        timeout: float,
        poll: float = 0.1,
        sleep: Callable[[float], object] = time.sleep,
    ) -> ModeAgreement:
        """Return when every living process serves the mode of ``revision``; blocks until then.

        Raises :class:`NotAcknowledged` after ``timeout`` seconds. The mode stays wanted: ask for
        the old one if you give up. Raises :class:`ModeReplaced` if another mode is wanted now.
        """
        end = self.clock() + timeout
        while True:
            with self._transaction():
                mode, newest = self._wanted()
                members = self._db.execute(
                    "SELECT who, revision, seen FROM mode_member WHERE name = ? ORDER BY who",
                    (self.name,),
                ).fetchall()
            if newest != revision:
                raise ModeReplaced(f"now {mode!r} is wanted")
            now = self.clock()
            living = {who: known for who, known, seen in members if seen > now - self.lifetime}
            missing = tuple(who for who, known in living.items() if known != revision)
            if not missing:
                silent = tuple(
                    who for who, known, _ in members if who not in living and known != revision
                )
                return ModeAgreement(tuple(living), silent)
            if now >= end:
                raise NotAcknowledged(mode, missing)
            sleep(min(poll, end - now))

    def join(self, label: str) -> ModeMember:
        """Take part. Call it before the process serves anything, and serve ``member.serving``."""
        return ModeMember(self, f"{label}/{secrets.token_hex(4)}")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _wanted(self) -> tuple[str, int]:
        row = self._db.execute(
            "SELECT mode, revision FROM mode_wanted WHERE name = ?", (self.name,)
        ).fetchone()
        return row[0], row[1]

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


class ModeMember:
    """One process. Make it with :meth:`ModeSwitch.join`.

    Call :meth:`beat` several times within the lifetime. If it returns another mode than the one you
    serve, finish what belongs to the old mode, change, and call :meth:`serve`.
    """

    def __init__(self, switch: ModeSwitch, who: str) -> None:
        self.who = who
        self._switch = switch
        self._until = float("-inf")
        self._serving: str | None = None
        self.beat()

    @property
    def serving(self) -> str:
        """The mode to serve now. Read it for each piece of work.

        Raises :class:`OutOfTouch` when the last report is older than half of the lifetime. The
        other half is for work that has begun: after it, others go on without this process.
        """
        if self._serving is None or self._switch.clock() >= self._until:
            raise OutOfTouch(f"{self.who} has to report before it may go on")
        return self._serving

    def beat(self) -> str:
        """Report what is served and return the mode that is wanted."""
        return self._report(self._serving)

    def serve(self, mode: str) -> str:
        """Report that ``mode`` is served from now on and nothing of the old one is running.

        Returns the wanted mode, which may have changed again.
        """
        return self._report(mode)

    def leave(self) -> None:
        """This process serves nothing any more. Nobody has to wait for it."""
        self._serving = None
        with self._switch._transaction():
            self._switch._db.execute(
                "DELETE FROM mode_member WHERE name = ? AND who = ?", (self._switch.name, self.who)
            )

    def _report(self, mode: str | None) -> str:
        switch = self._switch
        now = switch.clock()
        in_touch = now < self._until
        with switch._transaction():
            wanted, revision = switch._wanted()
            mode = wanted if mode is None else mode  # a new process starts with what is wanted
            # Confirmed is the wish, not the name: the same mode may be wanted for a second time.
            switch._db.execute(
                "INSERT INTO mode_member VALUES (?, ?, ?, ?) ON CONFLICT DO UPDATE SET"
                " revision = CASE WHEN ? THEN excluded.revision ELSE revision END,"
                " seen = excluded.seen",
                (
                    switch.name,
                    self.who,
                    revision if mode == wanted else 0,
                    now,
                    mode == wanted,
                ),
            )
        self._serving = mode
        # Whoever was away may not go on in the old mode, as nobody has waited for that.
        if in_touch or mode == wanted:
            self._until = now + switch.lifetime / 2
        return wanted
