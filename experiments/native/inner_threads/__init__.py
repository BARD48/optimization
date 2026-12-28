"""Split the work of one compiled call over threads of its own."""

from experiments.native.inner_threads.optimized import dot_many_threads

__all__ = ["dot_many_threads"]
