"""Remember which effects have happened, in the same transaction as the effect.

Queues, webhooks and clients deliver the same thing twice. If the key of a delivery is stored
together with its effect, there is no moment at which one exists without the other. An effect
outside the database cannot be tied to it like that; then the honest answer after a crash is
"unknown".
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any


class KeyReused(ValueError):
    """The key was used before with other content: a mistake of the sender, not a repetition."""


class EffectUnknown(Exception):
    """An outside effect was started and its end was never recorded.

    It is running right now, or its process died. Ask the outside system, then call
    :meth:`EffectLog.settle` or :meth:`EffectLog.forget`.
    """


class EffectLog:
    """The keys and results of effects, in a table of the database that the effects change.

    ``connection`` must not be inside a transaction when a method is called. Use one connection and
    one log per thread; threads and processes meet in the database, where the second delivery of a
    key waits until the first is over.
    """

    def __init__(
        self, connection: sqlite3.Connection, *, clock: Callable[[], float] = time.time
    ) -> None:
        self._db = connection
        self._clock = clock
        with self._transaction():
            connection.execute(
                "CREATE TABLE IF NOT EXISTS effect_log (key TEXT PRIMARY KEY, content TEXT NOT"
                " NULL, state TEXT NOT NULL, result TEXT, at REAL NOT NULL) WITHOUT ROWID"
            )

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        if self._db.in_transaction:
            raise RuntimeError("the connection is already inside a transaction")
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def once(self, key: str, content: Any, effect: Callable[[sqlite3.Connection], Any]) -> Any:
        """Run ``effect(connection)`` if the key is new; otherwise return the first result.

        The effect works through the given connection and must not commit. If it raises, everything
        is rolled back, the error is passed on and the key stays unused. Its result must be JSON,
        and is returned as it reads back, so that the first answer equals all later ones.

        ``content`` (JSON as well) is what was asked for; :class:`KeyReused` is raised if the key
        was used for something else.
        """
        print_of_content = _fingerprint(content)
        with self._transaction():
            found, result = self._find(key, print_of_content)
            if not found:
                self._start(key, print_of_content)
                outcome = effect(self._db)
                if not self._db.in_transaction:
                    raise RuntimeError("the effect ended the transaction; it must not commit")
                result = self._end(key, outcome)
            return result

    def once_outside(
        self,
        key: str,
        content: Any,
        effect: Callable[[], Any],
        *,
        not_done: tuple[type[Exception], ...] = (),
    ) -> Any:
        """The same for an effect outside the database, such as a payment or a message.

        The start is recorded before the effect and the result after it. If no result is there on
        the next delivery, :class:`EffectUnknown` is raised and the effect is not repeated.
        ``not_done`` names the errors which prove that nothing happened, for example a refused
        connection; after one of these the key can be used again.
        """
        print_of_content = _fingerprint(content)
        with self._transaction():
            found, result = self._find(key, print_of_content)
            if found:
                return result
            self._start(key, print_of_content)
        try:
            outcome = effect()
        except not_done:
            self.forget(key)
            raise
        return self.settle(key, outcome)

    def settle(self, key: str, result: Any) -> Any:
        """Record that a started effect did happen. ``KeyError`` if none is open for this key."""
        with self._transaction():
            return self._end(key, result)

    def forget(self, key: str) -> None:
        """Record that a started effect did not happen, so that the key can be used again."""
        with self._transaction():
            self._changed(key, "DELETE FROM effect_log WHERE key = ? AND state = 'started'", (key,))

    def purge(self, older_than: float) -> int:
        """Delete results older than ``older_than`` seconds; effects still unknown are kept.

        After that a repeated delivery counts as new. Keep results longer than anybody repeats.
        """
        with self._transaction():
            return self._db.execute(
                "DELETE FROM effect_log WHERE state = 'done' AND at < ?",
                (self._clock() - older_than,),
            ).rowcount

    def _find(self, key: str, content: str) -> tuple[bool, Any]:
        row = self._db.execute(
            "SELECT content, state, result FROM effect_log WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            return False, None
        if row[0] != content:
            raise KeyReused(f"{key!r} was used for other content")
        if row[1] != "done":
            raise EffectUnknown(f"{key!r} was started, and nobody recorded what came of it")
        return True, json.loads(row[2])

    def _start(self, key: str, content: str) -> None:
        self._db.execute(
            "INSERT INTO effect_log (key, content, state, at) VALUES (?, ?, 'started', ?)",
            (key, content, self._clock()),
        )

    def _end(self, key: str, result: Any) -> Any:
        body = json.dumps(result)
        self._changed(
            key,
            "UPDATE effect_log SET state = 'done', result = ?, at = ?"
            " WHERE key = ? AND state = 'started'",
            (body, self._clock(), key),
        )
        return json.loads(body)

    def _changed(self, key: str, statement: str, values: tuple[object, ...]) -> None:
        if self._db.execute(statement, values).rowcount == 0:
            raise KeyError(f"no effect is open for {key!r}")


def _fingerprint(content: Any) -> str:
    """The same for equal content; the order of the keys of an object does not matter."""
    body = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()
