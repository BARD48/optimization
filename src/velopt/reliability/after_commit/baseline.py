"""The usual way: the effect happens where the code stands, inside the transaction."""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator


class EffectInside:
    """One transaction for each block, and effects at once."""

    def __init__(self, execute: Callable[[str], object]) -> None:
        self._execute = execute

    @contextlib.contextmanager
    def atomic(self) -> Iterator[None]:
        self._execute("BEGIN")
        try:
            yield
            self._execute("COMMIT")
        except BaseException:
            with contextlib.suppress(Exception):
                self._execute("ROLLBACK")
            raise

    def on_commit(self, hook: Callable[[], object]) -> None:
        hook()
