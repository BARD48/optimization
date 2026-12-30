"""A fixed piece of work, timed around each run, that shows whether the machine stayed the same."""

from velopt.measurement.reference_work.optimized import (
    ReferencedRun,
    ReferenceWork,
    comparable,
    fixed_work,
)

__all__ = ["ReferenceWork", "ReferencedRun", "comparable", "fixed_work"]
