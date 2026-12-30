"""The usual way: read the process maximum when the job is done."""

from __future__ import annotations

from collections.abc import Callable

from velopt.measurement.process_memory import process_memory


class JobPeak:
    """``job.peak`` is the highest memory since the process started, not since the job did."""

    def __init__(
        self, process_maximum: Callable[[], int | None] = lambda: process_memory().peak_rss
    ) -> None:
        self._process_maximum = process_maximum
        self.peak: int | None = None

    def __enter__(self) -> JobPeak:
        return self

    def __exit__(self, *error: object) -> None:
        self.peak = self._process_maximum()
