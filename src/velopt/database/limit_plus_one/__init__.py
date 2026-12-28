"""Fetch up to a cap and know, without a second query, whether there was more."""

from velopt.database.limit_plus_one.optimized import Capped, fetch_capped

__all__ = ["Capped", "fetch_capped"]
