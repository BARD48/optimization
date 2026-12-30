"""The usual way: every refusal is taken for "too many calls at the same time"."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from velopt.concurrency.refusal_cause.optimized import RefusalCause


class PlainCall:
    def answered(self) -> None:
        """An answer is no news here."""
        return

    def refused(self, *, stated: RefusalCause | None = None) -> RefusalCause:
        return stated or "parallel"


class EveryRefusalCounts:
    @contextmanager
    def watch(self) -> Iterator[PlainCall]:
        yield PlainCall()
