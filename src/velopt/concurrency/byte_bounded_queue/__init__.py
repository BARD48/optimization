"""An async queue that is full when it holds too many bytes, not only too many items."""

from velopt.concurrency.byte_bounded_queue.optimized import ByteQueue

__all__ = ["ByteQueue"]
