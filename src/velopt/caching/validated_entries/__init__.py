"""A cache that neither stores nor returns results that cannot be used."""

from velopt.caching.validated_entries.optimized import ValidatedCache

__all__ = ["ValidatedCache"]
