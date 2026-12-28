"""Experiment: keep long values of a column apart from their rows. It moves the cost around."""

from experiments.database.out_of_line_values.optimized import Storage, read_storage, store_apart

__all__ = ["Storage", "read_storage", "store_apart"]
