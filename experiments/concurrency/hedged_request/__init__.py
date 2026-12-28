"""Send a second, identical request when the first one is late."""

from experiments.concurrency.hedged_request.optimized import hedged_request

__all__ = ["hedged_request"]
