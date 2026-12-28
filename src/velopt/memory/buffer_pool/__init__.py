"""Reuse large temporary buffers instead of allocating one for every operation."""

from velopt.memory.buffer_pool.optimized import BufferPool

__all__ = ["BufferPool"]
