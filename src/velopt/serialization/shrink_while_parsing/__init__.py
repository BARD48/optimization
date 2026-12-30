"""Turn known records into small values while a JSON document is parsed."""

from velopt.serialization.shrink_while_parsing.optimized import (
    Kind,
    UnknownShape,
    loads_shrunk,
)

__all__ = ["Kind", "UnknownShape", "loads_shrunk"]
