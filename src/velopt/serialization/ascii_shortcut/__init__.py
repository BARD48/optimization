"""Prepare text for comparison, with a short cut for plain ASCII."""

from velopt.serialization.ascii_shortcut.optimized import casefold_text, search_text

__all__ = ["casefold_text", "search_text"]
