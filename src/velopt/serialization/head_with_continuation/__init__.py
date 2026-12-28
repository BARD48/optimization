"""Cut only the largest results of a bounded response, and give a handle to the rest."""

from velopt.serialization.head_with_continuation.optimized import (
    Continuations,
    Excerpt,
    UnknownHandle,
)

__all__ = ["Continuations", "Excerpt", "UnknownHandle"]
