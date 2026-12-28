"""Background work with a context, a time limit and an owner of its own."""

from velopt.concurrency.detached_scope.optimized import (
    DetachedCounts,
    DetachedOwner,
    DetachedRefused,
    DetachedTooLong,
    run_detached,
)

__all__ = [
    "DetachedCounts",
    "DetachedOwner",
    "DetachedRefused",
    "DetachedTooLong",
    "run_detached",
]
