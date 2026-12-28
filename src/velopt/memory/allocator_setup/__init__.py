"""Start a child so that glibc returns large freed buffers instead of keeping them."""

from velopt.memory.allocator_setup.optimized import (
    UnsupportedAllocator,
    allocator_environment,
    supported,
)

__all__ = ["UnsupportedAllocator", "allocator_environment", "supported"]
