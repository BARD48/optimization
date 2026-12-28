"""Use a local snapshot instead of a read, as long as its greatest possible age is known."""

from velopt.caching.proven_fresh_snapshot.optimized import ProvenSnapshot, SendMarker

__all__ = ["ProvenSnapshot", "SendMarker"]
