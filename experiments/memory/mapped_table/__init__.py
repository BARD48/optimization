"""A table of floats that is read from a mapped file, row by row, instead of being loaded."""

from experiments.memory.mapped_table.optimized import MappedTable, TableError, write_table

__all__ = ["MappedTable", "TableError", "write_table"]
