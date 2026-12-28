"""Limits that were learned the hard way, kept over a restart and shared between instances.

A client learns by refusals how large a request may be or how many may run at once. Kept in memory
only, the lesson is lost with every restart and paid for again. Here each instance writes what it
learned to a small file of its own, with an expiry, and reads those of the others. What comes from
elsewhere can only make a limit stricter, never looser, and never lifts it above the configured
ceiling. If the folder cannot be used, everything works as it did in memory.
"""

from __future__ import annotations

import json
import math
import os
import re
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
_LARGEST_FILE = 1 << 18


class LearnedState:
    """Learned upper limits by name; smaller is stricter.

    ``ceilings`` names every limit and its configured value, which is never exceeded. ``folder``
    is shared by all instances and holds nothing else. ``instance`` is this one's name: the same
    after a restart, and never used by two running processes at once. A lesson is forgotten ``ttl``
    seconds after it was learned, because the other side may have changed.

    No method raises an error of the file system. ``problem`` holds the last one, or ``None`` if
    the last write went well. ``clock`` is the wall clock, as times must outlive the process.

    Thread-safe. :meth:`get` only looks into memory; the others may touch the disk.
    """

    def __init__(
        self,
        folder: str | os.PathLike[str],
        instance: str,
        ceilings: Mapping[str, float],
        *,
        ttl: float = 86_400.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not _NAME.fullmatch(instance):
            raise ValueError("instance must be 1 to 100 letters, digits, dots, dashes, underscores")
        if ttl <= 0:
            raise ValueError("ttl must be positive")
        if not all(_usable(ceiling) for ceiling in ceilings.values()):
            raise ValueError("every ceiling must be a positive number")
        self.ttl = ttl
        self.problem: OSError | None = None
        self._ceilings = dict(ceilings)
        self._folder = Path(folder)
        self._file = self._folder / f"{instance}.json"
        self._clock = clock
        self._lock = threading.Lock()
        self._own = self._read(self._file)
        self._others: list[dict[str, tuple[float, float]]] = []
        self.refresh()

    def get(self, name: str) -> float:
        """The limit to respect now: the smallest of the ceiling and all lessons that are fresh.

        Raises ``KeyError`` for a name without a ceiling.
        """
        limit, now = self._ceilings[name], self._clock()
        for lessons in (self._own, *self._others):
            value, until = lessons.get(name, (limit, now))
            if until > now:
                limit = min(limit, value)
        return limit

    def learn(self, name: str, value: float) -> float:
        """Replace this instance's own lesson, stricter or looser, and return :meth:`get`.

        A value above the ceiling counts as the ceiling. The file is written when the value has
        changed or half of its time is over, so that repeating a lesson costs nothing.
        """
        ceiling = self._ceilings[name]
        if not _usable(value):
            raise ValueError(f"a limit must be a positive number, not {value!r}")
        value = min(value, ceiling)
        now = self._clock()
        with self._lock:
            known, until = self._own.get(name, (None, 0.0))
            if known != value or until - now <= self.ttl / 2 or self.problem is not None:
                self._own = {**self._own, name: (value, now + self.ttl)}
                self._write()
        return self.get(name)

    def refresh(self) -> None:
        """Read what the other instances have learned. Call it now and then, not per request."""
        try:
            files = sorted(self._folder.glob("*.json"))
        except OSError:
            files = []
        with self._lock:
            found = {file: self._read(file) for file in files if file != self._file}
            self._others = [lessons for lessons in found.values() if lessons]
        for file, lessons in found.items():
            if not lessons:
                self._clean(file)

    def _read(self, file: Path) -> dict[str, tuple[float, float]]:
        """The fresh lessons in a file. Whatever is missing, damaged or impossible is left out."""
        now = self._clock()
        try:
            with open(file, "rb") as source:
                body = json.loads(source.read(_LARGEST_FILE))
            lessons = {
                name: (body[name][0], body[name][1]) for name in self._ceilings if name in body
            }
        except (OSError, ValueError, TypeError, LookupError, RecursionError):
            return {}
        return {
            name: (value, until)
            for name, (value, until) in lessons.items()
            # A time further ahead than anyone would write comes from a wrong clock.
            if _usable(value) and _usable(until) and now < until <= now + self.ttl
        }

    def _write(self) -> None:
        """Replace the file in one step, so that a reader or a crash never meets half of it."""
        new = self._file.with_suffix(".new")
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            with open(new, "w", encoding="utf-8") as target:
                json.dump(self._own, target)
                target.flush()
                os.fsync(target.fileno())
            os.replace(new, self._file)
            self.problem = None
        except OSError as error:
            self.problem = error

    def _clean(self, file: Path) -> None:
        """Delete the file of an instance that has not written for so long that it is gone."""
        try:
            if file.stat().st_mtime < self._clock() - 2 * self.ttl:
                file.unlink()
        except OSError:
            return  # somebody else was faster, or it must not be deleted


def _usable(value: Any) -> bool:
    number = isinstance(value, int | float) and not isinstance(value, bool)
    return number and math.isfinite(value) and value > 0
