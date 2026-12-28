"""A fair semaphore for asyncio: whoever finishes hands the slot to the first in line."""

from velopt.concurrency.direct_handoff.optimized import HandoffSemaphore

__all__ = ["HandoffSemaphore"]
