"""Transform a CSV table row by row, from input to output, without ever holding the table."""

from velopt.memory.streamed_table.optimized import RowError, transform_rows

__all__ = ["RowError", "transform_rows"]
