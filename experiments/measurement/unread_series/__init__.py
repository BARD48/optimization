"""Experiment: stop storing the telemetry that no known reader asks for."""

from experiments.measurement.unread_series.optimized import (
    SeriesReport,
    now_needed,
    unread_series,
)

__all__ = ["SeriesReport", "now_needed", "unread_series"]
