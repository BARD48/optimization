"""Notice that a generated text has begun to repeat itself, and stop reading it."""

from velopt.documents.repetition_stop.optimized import (
    GuardedText,
    Loop,
    RepetitionGuard,
    read_until_loop,
)

__all__ = ["GuardedText", "Loop", "RepetitionGuard", "read_until_loop"]
