"""The usual way: every series that arrives is stored."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from experiments.measurement.unread_series.optimized import SeriesReport


def keep_everything(stored: Iterable[str], readers: Mapping[str, str | None]) -> SeriesReport:
    """Keep each series, whoever reads it."""
    del readers
    return SeriesReport(drop=(), keep=dict.fromkeys(stored, "everything is kept"), doubts=())
