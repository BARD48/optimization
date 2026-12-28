"""Tell "there is nothing" from "I could not read it", and handle each on purpose."""

from velopt.reliability.unusable_is_not_empty.optimized import (
    Empty,
    Ok,
    Outcome,
    Unusable,
    UnusableAnswer,
    interpret,
    resolve,
)

__all__ = ["Empty", "Ok", "Outcome", "Unusable", "UnusableAnswer", "interpret", "resolve"]
