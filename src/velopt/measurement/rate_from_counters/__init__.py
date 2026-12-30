"""A rate from the raw counters of several replicas that restart, join and leave."""

from velopt.measurement.rate_from_counters.optimized import CounterRate, RateReading

__all__ = ["CounterRate", "RateReading"]
