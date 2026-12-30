"""A rewritten statement measured with and without the indexes it relies on."""

from experiments.database.rewrite_without_index.optimized import count_each, whole_table_reads

__all__ = ["count_each", "whole_table_reads"]
