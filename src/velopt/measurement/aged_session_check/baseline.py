"""The usual way: a new connection, a few runs, the median."""

from __future__ import annotations

import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import TypeVar

from velopt.measurement.aged_session_check.optimized import AgedReport

S = TypeVar("S")


def fresh_only(
    open_session: Callable[[], AbstractContextManager[S]],
    run: Callable[[S], object],
    *,
    fresh_sessions: int = 5,
    clock: Callable[[], float] = time.perf_counter,
) -> AgedReport:
    """The first execution on new sessions. There is no long-lived session, so no change."""
    fresh = []
    for _ in range(fresh_sessions):
        with open_session() as session:
            start = clock()
            run(session)
            fresh.append(clock() - start)
    return AgedReport(tuple(fresh), (), None, None)
