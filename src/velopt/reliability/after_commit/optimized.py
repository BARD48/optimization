"""Mails, messages and cache updates belong to work that is committed, not to work that is tried.

An effect that happens inside a transaction cannot be taken back when the transaction is. Here it
is registered instead, runs after the commit, and is forgotten after a rollback. Nested blocks use
savepoints: what is undone by one of them takes its effects with it.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Callable, Iterator

Hook = Callable[[], object]

_logger = logging.getLogger(__name__)


def _log(hook: Hook, error: Exception) -> None:
    name = getattr(hook, "__qualname__", type(hook).__name__)
    _logger.error("hook %s failed after the commit", name, exc_info=error)


class AfterCommit:
    """Transactions of one database connection, with hooks that run after the commit.

    ``execute`` runs one SQL statement on that connection, which must not begin transactions by
    itself: for ``sqlite3`` open it with ``isolation_level=None``, for other drivers switch
    autocommit on.

    A hook that raises an ``Exception`` does not stop the next one, and the caller does not get the
    error, because the work *is* committed. ``on_error(hook, error)`` is called instead; by default
    it writes to the log. Like the connection, an object belongs to one thread at a time.
    """

    def __init__(
        self,
        execute: Callable[[str], object],
        *,
        on_error: Callable[[Hook, Exception], object] = _log,
    ) -> None:
        self._execute, self._on_error = execute, on_error
        self._levels: list[list[Hook]] = []  # the hooks of each open block, outermost first

    @contextlib.contextmanager
    def atomic(self) -> Iterator[None]:
        """A transaction, or a savepoint inside of one. Any exception undoes it and goes on."""
        depth = len(self._levels)
        savepoint = f"after_commit_{depth}"
        self._execute(f"SAVEPOINT {savepoint}" if depth else "BEGIN")
        hooks: list[Hook] = []
        self._levels.append(hooks)
        try:
            yield
            self._execute(f"RELEASE SAVEPOINT {savepoint}" if depth else "COMMIT")
        except BaseException:
            # Errors here are left out in favour of the first one. When an undo fails, the database
            # has ended the transaction by itself, and the outer COMMIT will fail too.
            with contextlib.suppress(Exception):
                if depth:
                    self._execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                    self._execute(f"RELEASE SAVEPOINT {savepoint}")
                else:
                    self._execute("ROLLBACK")
            raise
        finally:
            self._levels.pop()
        if depth:
            self._levels[-1].extend(hooks)  # not final before the outermost commit
        else:
            self._run(hooks)

    def on_commit(self, hook: Hook) -> None:
        """Run ``hook`` once everything around this call is committed, in order of registration.

        Outside of :meth:`atomic` there is nothing to wait for, and it runs at once.
        """
        if self._levels:
            self._levels[-1].append(hook)
        else:
            self._run([hook])

    def _run(self, hooks: list[Hook]) -> None:
        for hook in hooks:
            try:
                hook()
            except Exception as error:
                self._on_error(hook, error)
