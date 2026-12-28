"""Fall back only to targets that do not share what has just run out."""

from velopt.reliability.independent_fallback.optimized import (
    Choice,
    NoIndependentTarget,
    Target,
    call_with_fallbacks,
    choose_fallbacks,
)

__all__ = ["Choice", "NoIndependentTarget", "Target", "call_with_fallbacks", "choose_fallbacks"]
