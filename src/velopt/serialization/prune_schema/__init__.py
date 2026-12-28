"""Leave titles, examples and unused definitions out of a JSON Schema, once."""

from velopt.serialization.prune_schema.optimized import ANNOTATIONS, prune_schema

__all__ = ["ANNOTATIONS", "prune_schema"]
