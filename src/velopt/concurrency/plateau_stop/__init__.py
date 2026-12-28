"""Stop a repair loop when it no longer improves and deliver the best version it has seen."""

from velopt.concurrency.plateau_stop.optimized import PlateauStop, Repaired

__all__ = ["PlateauStop", "Repaired"]
