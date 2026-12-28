"""Many updates, few deliveries: only the latest state is sent, at most once per interval."""

from velopt.concurrency.coalesced_updates.optimized import Coalescer

__all__ = ["Coalescer"]
