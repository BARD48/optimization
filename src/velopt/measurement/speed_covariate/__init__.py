"""Compare two variants with the speed of the machine taken out, and say how sure that is."""

from velopt.measurement.speed_covariate.optimized import (
    SpeedAdjusted,
    SpeedRun,
    adjust_for_speed,
    student_quantile,
)

__all__ = ["SpeedAdjusted", "SpeedRun", "adjust_for_speed", "student_quantile"]
