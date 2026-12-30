"""Find out whether a safety limit has room to spare, by running with a much tighter one."""

from velopt.measurement.tightened_limit_probe.optimized import MarginVerdict, margin_probe

__all__ = ["MarginVerdict", "margin_probe"]
