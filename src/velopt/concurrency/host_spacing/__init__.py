"""A minimal pause between requests to the same host, without holding up the others."""

from velopt.concurrency.host_spacing.optimized import PerKeySpacing

__all__ = ["PerKeySpacing"]
