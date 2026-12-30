"""Periodic loops with one owner at a time, ready to live in a process of their own.

Loops started inside every server process run once for each replica and compete with requests for
the event loop. Here they are run by a :class:`LoopHost`, and only the holder of a lease runs
rounds. Start the host in a small process of its own. While changing over, a server that still
runs the loops inside takes the same lease, so old and new form never do a round side by side.

The lease lives in an SQLite file that all candidates can reach, on one machine. It expires if it
is not renewed, so another candidate takes over after a crash. A round that runs while the owner
has lost the lease (a long stall of the process) is not stopped: make rounds safe to repeat.
"""

from __future__ import annotations

import asyncio
import contextlib
import math
import os
import sqlite3
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock


class SqliteLease:
    """A named lease in an SQLite file, held for ``ttl`` seconds from each renewal.

    The clock is the wall clock, because processes must agree on it. Thread-safe; each process
    needs an instance of its own.
    """

    def __init__(
        self,
        path: str | Path,
        name: str,
        *,
        ttl: float,
        owner: str | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not 0 < ttl < math.inf:
            raise ValueError("ttl must be a positive number of seconds")
        self.name = name
        self.ttl = ttl
        self.owner = owner or f"{os.getpid()}-{uuid.uuid4().hex}"
        self._clock = clock
        self._lock = Lock()
        self._db = sqlite3.connect(path, timeout=1.0, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS lease (name TEXT PRIMARY KEY, owner TEXT, until REAL)"
        )

    def hold(self) -> bool:
        """Take the lease if it is free or expired, or renew it. ``False`` if another has it."""
        with self._lock:
            try:
                self._db.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError:
                return False  # the file is busy: better to skip a round than to assume
            try:
                now = self._clock()
                row = self._db.execute(
                    "SELECT owner, until FROM lease WHERE name = ?", (self.name,)
                ).fetchone()
                mine = row is None or row[0] == self.owner or row[1] <= now
                if mine:
                    self._db.execute(
                        "INSERT OR REPLACE INTO lease VALUES (?, ?, ?)",
                        (self.name, self.owner, now + self.ttl),
                    )
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
        return mine

    def release(self) -> None:
        """Give the lease up, if it is held by this owner."""
        with self._lock:
            self._db.execute(
                "DELETE FROM lease WHERE name = ? AND owner = ?", (self.name, self.owner)
            )

    def close(self) -> None:
        with self._lock:
            self._db.close()


@dataclass
class LoopStatus:
    """``failures`` counts failed rounds in a row; a loop with too many is ``given_up``."""

    rounds: int = 0
    failures: int = 0
    given_up: bool = False
    last_error: str | None = None


class LoopHost:
    """Runs named loops while it holds the lease.

    Each loop has a task of its own, so a slow one delays no other. The lease is renewed in the
    background while rounds run, and asked again before every round. A round that raises is tried
    again after the interval; after ``max_failures`` in a row the loop is given up.
    """

    def __init__(
        self,
        lease: SqliteLease,
        *,
        max_failures: int = 5,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if max_failures < 1:
            raise ValueError("max_failures must be at least 1")
        self._lease = lease
        self._max_failures = max_failures
        self._sleep = sleep
        self._loops: dict[str, tuple[float, Callable[[], Awaitable[object]]]] = {}
        self._status: dict[str, LoopStatus] = {}

    def add(self, name: str, interval: float, step: Callable[[], Awaitable[object]]) -> None:
        if not 0 < interval < math.inf:
            raise ValueError("interval must be a positive number of seconds")
        if name in self._loops:
            raise ValueError(f"there is already a loop {name!r}")
        self._loops[name] = (interval, step)
        self._status[name] = LoopStatus()

    def status(self) -> dict[str, LoopStatus]:
        return {name: replace(status) for name, status in self._status.items()}

    async def run(self, stop: asyncio.Event) -> None:
        """Run until ``stop`` is set, then let running rounds finish and release the lease.

        Cancelling this call cancels the rounds as well.
        """
        renew = asyncio.ensure_future(self._renew(stop))
        try:
            async with asyncio.TaskGroup() as group:
                for name in self._loops:
                    group.create_task(self._loop(name, stop))
        finally:
            renew.cancel()
            await asyncio.wait([renew])
            self._lease.release()

    async def _renew(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            with contextlib.suppress(sqlite3.Error):  # asked again before the next round
                self._lease.hold()
            await self._sleep(self._lease.ttl / 3)

    async def _loop(self, name: str, stop: asyncio.Event) -> None:
        interval, step = self._loops[name]
        status = self._status[name]
        while not stop.is_set():
            wait = self._lease.ttl / 3
            if self._lease.hold():
                wait = interval
                try:
                    await step()
                except Exception as error:
                    status.failures += 1
                    status.last_error = f"{type(error).__name__}: {error}"
                    if status.failures >= self._max_failures:
                        status.given_up = True
                        return
                else:
                    status.rounds += 1
                    status.failures = 0
            await self._pause(wait, stop)

    async def _pause(self, seconds: float, stop: asyncio.Event) -> None:
        tasks = [asyncio.ensure_future(self._sleep(seconds)), asyncio.ensure_future(stop.wait())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.wait(tasks)
