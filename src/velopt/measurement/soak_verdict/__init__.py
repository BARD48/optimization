"""Did memory grow during a long run? A robust answer instead of last minus first."""

from velopt.measurement.soak_verdict.optimized import GrowthVerdict, assess_growth

__all__ = ["GrowthVerdict", "assess_growth"]
