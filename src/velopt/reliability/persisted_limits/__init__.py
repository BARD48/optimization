"""Learned limits that survive a restart; those of other instances can only tighten them."""

from velopt.reliability.persisted_limits.optimized import LearnedState

__all__ = ["LearnedState"]
