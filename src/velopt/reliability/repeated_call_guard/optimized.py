"""Notices when an automated loop calls the same thing again, or keeps failing, and gets it going.

A program that chooses its next call from the answers so far can get stuck: it asks what it has
asked, or tries what has just failed. Each round costs a call and room in its history. The guard
gives back the known answer without a call, then says so, and in the end takes the option away.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Advice:
    """What to do with a call. ``run``: make it, then report it with :meth:`RepeatGuard.after`."""

    run: bool
    #: The answer of the same call before, if ``run`` and ``withdrawn`` are both false.
    answer: Any = None
    #: Words for whoever chooses the next call.
    warning: str | None = None
    #: The option is not to be used or offered any more in this run.
    withdrawn: bool = False


class RepeatGuard:
    """The calls of one run of one loop. Make a new object for each run.

    Every option (the ``name`` of a call) has a count of calls in a row that brought nothing new:
    equal calls, calls that differ only in letter case or white space and had the same answer, and
    failures. From ``warn_after`` on there is a warning, at ``withdraw_after`` the option is
    withdrawn. A call that brings something new sets the count of its option back to 0.

    Name in ``changing`` the calls whose answer may be another one next time, such as asking for a
    status, and those that have an effect. They always run, and only their failures count.

    ``arguments`` consist of mappings, lists, strings, numbers, booleans and ``None``; anything else
    raises ``TypeError``. Numbers are never treated as similar. Known answers are kept for the last
    ``remember`` calls; they are handed out as they are, so do not change them. Thread-safe.
    """

    def __init__(
        self,
        *,
        changing: Collection[str] = (),
        warn_after: int = 2,
        withdraw_after: int = 4,
        remember: int = 256,
    ) -> None:
        if not 1 <= warn_after <= withdraw_after or remember < 1:
            raise ValueError("needs 1 <= warn_after <= withdraw_after and remember >= 1")
        if isinstance(changing, str):
            raise ValueError("changing must be a collection of names, not a string")
        self._changing = frozenset(changing)
        self._warn_after, self._withdraw_after, self._remember = (
            warn_after,
            withdraw_after,
            remember,
        )
        self._lock = threading.Lock()
        self._known: OrderedDict[bytes, Any] = OrderedDict()  # by the exact call
        self._similar: OrderedDict[bytes, Any] = OrderedDict()  # without case and white space
        self._fruitless: OrderedDict[str, int] = OrderedDict()

    def before(self, name: str, arguments: Mapping[str, Any]) -> Advice:
        """Ask before each call whether to make it."""
        exact = _digest(name, arguments, similar=False)
        with self._lock:
            if self._fruitless.get(name, 0) >= self._withdraw_after:
                return Advice(False, warning=self._warning(name), withdrawn=True)
            if name in self._changing or exact not in self._known:
                return Advice(True)
            self._known.move_to_end(exact)
            self._count(name)
            if self._fruitless[name] >= self._withdraw_after:
                return Advice(False, warning=self._warning(name), withdrawn=True)
            return Advice(False, self._known[exact], self._warning(name))

    def after(
        self, name: str, arguments: Mapping[str, Any], answer: Any, *, failed: bool = False
    ) -> str | None:
        """Report a call that was made. Returns a warning if it is time for one.

        A failed call may be made again with the same arguments: its answer is not kept.
        """
        exact = _digest(name, arguments, similar=False)
        similar = _digest(name, arguments, similar=True)
        with self._lock:
            if failed:
                self._count(name)
                return self._warning(name)
            if name in self._changing:
                self._fruitless.pop(name, None)
                return None
            same = similar in self._similar and bool(self._similar[similar] == answer)
            _keep(self._known, exact, answer, self._remember)
            _keep(self._similar, similar, answer, self._remember)
            if same:
                self._count(name)
            else:
                self._fruitless.pop(name, None)
            return self._warning(name)

    def forget(self) -> None:
        """Call it when something was changed, for example after a write: known answers are old."""
        with self._lock:
            self._known.clear()
            self._similar.clear()

    @property
    def withdrawn(self) -> frozenset[str]:
        """Options to leave out when you offer the next choice."""
        with self._lock:
            return frozenset(
                name for name, count in self._fruitless.items() if count >= self._withdraw_after
            )

    def _count(self, name: str) -> None:
        _keep(self._fruitless, name, self._fruitless.get(name, 0) + 1, self._remember)

    def _warning(self, name: str) -> str | None:
        count = self._fruitless.get(name, 0)
        if count < self._warn_after:
            return None
        start = f"The last {count} calls of {name!r} failed or brought nothing new. "
        if count >= self._withdraw_after:
            return start + "It is no longer available: go on with what is known."
        return start + f"Change the arguments or go on; it is withdrawn at {self._withdraw_after}."


def _keep(store: OrderedDict[Any, Any], key: Any, value: Any, most: int) -> None:
    store[key] = value
    store.move_to_end(key)
    if len(store) > most:
        store.popitem(last=False)


def _digest(name: str, arguments: Mapping[str, Any], *, similar: bool) -> bytes:
    text = json.dumps(name) + _canonical(arguments, similar)
    return hashlib.sha256(text.encode()).digest()


def _canonical(value: Any, similar: bool) -> str:
    """Equal text for equal values only. ``1``, ``1.0``, ``"1"`` and ``True`` are all different."""
    match value:
        case str():
            return json.dumps(" ".join(value.split()).casefold() if similar else value)
        case None | bool() | int() | float():
            return json.dumps(value)
        case Mapping():
            items = ((_canonical(k, False), _canonical(v, similar)) for k, v in value.items())
            return "{" + ",".join(f"{k}:{v}" for k, v in sorted(items)) + "}"
        case list() | tuple():
            return "[" + ",".join(_canonical(item, similar) for item in value) + "]"
    raise TypeError(f"arguments must be made of plain values, not {type(value).__name__}")
