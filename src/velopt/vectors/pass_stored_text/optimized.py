"""Copy the text of a stored vector after a check, without turning it into numbers and back."""

from __future__ import annotations

import re

# Possessive repeats (``*+``, ``++``, ``?+``) never give back what they took. A number can be read
# in one way only, so nothing is lost by that, and a text that does not match fails in linear time.
_NUMBER = r"-?+(?:0|[1-9][0-9]*+)(?:\.[0-9]++)?+(?:[eE][-+]?+[0-9]++)?+"
_VECTOR = re.compile(rf"\[{_NUMBER}(?:,{_NUMBER})*+\]")


def copy_vector_text(text: str, *, dims: int | None = None) -> str:
    """Return ``text`` itself if it is the text of a vector, or raise ``ValueError``.

    Accepted is ``[v,v,...]`` with at least one component, no spaces, and components written as JSON
    numbers in ASCII digits. This is what ``vectors.vector_text`` writes and what vector columns of
    databases give out. ``dims`` is the number of components expected.

    The value of a component is not looked at: ``1e999`` is a well-formed number, although no float
    can hold it. The check takes time in proportion to the length of the text, also for text made to
    be slow. Thread-safe.
    """
    if not _VECTOR.fullmatch(text):
        raise ValueError("the text is not a vector")
    if dims is not None and text.count(",") + 1 != dims:
        raise ValueError(f"expected {dims} components, got {text.count(',') + 1}")
    return text
