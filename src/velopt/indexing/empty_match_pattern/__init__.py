"""Build and check patterns that do not match an empty piece between all characters."""

from velopt.indexing.empty_match_pattern.optimized import find_empty_matches, safe_remove_pattern

__all__ = ["find_empty_matches", "safe_remove_pattern"]
