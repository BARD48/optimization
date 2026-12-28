"""Stop calling a dependency that is down, and look again after a rest."""

from velopt.reliability.cooldown.optimized import Breaker, CoolingDown

__all__ = ["Breaker", "CoolingDown"]
