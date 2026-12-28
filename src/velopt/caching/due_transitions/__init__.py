"""Turn dates that are reached into change events, each exactly once."""

from velopt.caching.due_transitions.optimized import Transition, TransitionClock

__all__ = ["Transition", "TransitionClock"]
