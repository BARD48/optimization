"""Give new requests less effort while the process is near its limit, and say that it did."""

from velopt.concurrency.load_dependent_effort.optimized import EffortGovernor, GivenEffort, Mark

__all__ = ["EffortGovernor", "GivenEffort", "Mark"]
