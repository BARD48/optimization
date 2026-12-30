"""Hide an optional package while a library that would load it is imported."""

from experiments.memory.hide_optional_import.optimized import (
    AlreadyLoaded,
    NotOptional,
    hidden_imports,
)

__all__ = ["AlreadyLoaded", "NotOptional", "hidden_imports"]
