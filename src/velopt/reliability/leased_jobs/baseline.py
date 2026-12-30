"""The usual way: a queue in memory. What was taken out is gone if the worker does not return."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class QueuedJob:
    id: int
    payload: Any


class MemoryQueue:
    """Fast, and empty after a restart."""

    def __init__(self) -> None:
        self._jobs: deque[QueuedJob] = deque()
        self._last_id = 0
        self.results: dict[int, Any] = {}

    def put(self, payload: Any) -> int:
        self._last_id += 1
        self._jobs.append(QueuedJob(self._last_id, payload))
        return self._last_id

    def take(self) -> QueuedJob | None:
        return self._jobs.popleft() if self._jobs else None

    def finish(self, job: QueuedJob, result: Any = None) -> None:
        self.results[job.id] = result

    def fail(self, job: QueuedJob, error: str) -> None:
        self._jobs.append(job)
