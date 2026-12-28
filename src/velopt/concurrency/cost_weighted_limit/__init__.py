"""A rate limit that charges each request by what it costs."""

from velopt.concurrency.cost_weighted_limit.optimized import Charge, WeightedAllowance

__all__ = ["Charge", "WeightedAllowance"]
