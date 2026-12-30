"""One run in a new process, with its result, its time and a peak that is its own."""

from velopt.measurement.fresh_process_run.optimized import (
    FreshRun,
    FreshRunFailed,
    FreshRunTimeout,
    run_fresh,
)

__all__ = ["FreshRun", "FreshRunFailed", "FreshRunTimeout", "run_fresh"]
