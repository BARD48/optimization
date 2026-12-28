"""Refuse patterns that could backtrack for ever, before they meet any input."""

from velopt.reliability.regex_guard.optimized import (
    GuardedPattern,
    InputTooLong,
    UnsafePattern,
    check_pattern,
    compile_guarded,
)

__all__ = [
    "GuardedPattern",
    "InputTooLong",
    "UnsafePattern",
    "check_pattern",
    "compile_guarded",
]
