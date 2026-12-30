"""Pour a table from one PostgreSQL server into another without looking at the rows."""

from velopt.database.copy_pipe.optimized import Piped, TablesDiffer, pipe_table

__all__ = ["Piped", "TablesDiffer", "pipe_table"]
