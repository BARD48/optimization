"""Many single requests, one downstream call: items that arrive together go together."""

from velopt.concurrency.batch_collector.optimized import BatchCollector

__all__ = ["BatchCollector"]
