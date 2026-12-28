"""Start a child whose threads share a few arenas of the C library's allocator."""

from experiments.memory.fewer_arenas.optimized import (
    UnsupportedAllocator,
    arena_environment,
    supported,
)

__all__ = ["UnsupportedAllocator", "arena_environment", "supported"]
