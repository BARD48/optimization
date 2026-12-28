"""Run CPU work in threads where compiled code lets go of the interpreter lock, else in a row."""

from velopt.native.parallel_batches.optimized import BatchError, map_batches

__all__ = ["BatchError", "map_batches"]
