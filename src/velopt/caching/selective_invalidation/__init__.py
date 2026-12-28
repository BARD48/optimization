"""Decisions that survive a change of the rules, unless the change can turn them around."""

from velopt.caching.selective_invalidation.optimized import Rule, RuleCache, deny_overrides

__all__ = ["Rule", "RuleCache", "deny_overrides"]
