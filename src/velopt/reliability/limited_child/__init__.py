"""Run a heavy or untrusted program so that it cannot take the service with it."""

from velopt.reliability.limited_child.optimized import ChildOutcome, ChildResult, run_limited

__all__ = ["ChildOutcome", "ChildResult", "run_limited"]
