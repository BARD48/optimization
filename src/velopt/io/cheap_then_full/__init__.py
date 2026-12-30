"""Try the cheap fetcher first, the full one only when the result is incomplete."""

from velopt.io.cheap_then_full.optimized import Escalated, EscalatingFetcher, site_of

__all__ = ["Escalated", "EscalatingFetcher", "site_of"]
