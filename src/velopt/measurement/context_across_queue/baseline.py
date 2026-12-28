"""The usual way: the worker starts a trace of its own."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from velopt.measurement.context_across_queue.optimized import QueueTrace, TraceContext


class NewRootTrace(QueueTrace):
    """Nothing travels with the job."""

    def carrier(self) -> dict[str, str]:
        return {}

    @contextmanager
    def carry_trace(
        self, carrier: Mapping[str, object] | None, name: str, *, attempt: int = 1
    ) -> Iterator[TraceContext]:
        with self._open(name, None, attempt) as context:
            yield context
