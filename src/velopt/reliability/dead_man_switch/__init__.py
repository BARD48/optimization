"""Alert when an expected sign of life is missing, not only when an error is reported."""

from velopt.reliability.dead_man_switch.optimized import ExpectedSigns, SignEvent

__all__ = ["ExpectedSigns", "SignEvent"]
