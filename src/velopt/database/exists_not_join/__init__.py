"""Ask whether a child exists, instead of joining all of them and removing the repeats."""

from velopt.database.exists_not_join.optimized import parents_with_child

__all__ = ["parents_with_child"]
