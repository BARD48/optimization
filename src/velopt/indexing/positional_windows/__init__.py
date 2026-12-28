"""Approximate phrase search that compares only windows sharing a rare word."""

from velopt.indexing.positional_windows.optimized import SimilarWindow, find_similar_windows

__all__ = ["SimilarWindow", "find_similar_windows"]
