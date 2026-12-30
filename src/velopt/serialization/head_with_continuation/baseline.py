"""The usual ways: send everything, or cut every result to the same length without a word."""

from __future__ import annotations

from collections.abc import Sequence


def respond(results: Sequence[str], budget: int | None = None) -> list[str]:
    """Without a budget nothing is lost and nothing is bounded; with one it is the other way."""
    if budget is None:
        return list(results)
    share = budget // max(1, len(results))
    return [
        text.encode("utf-8", "surrogatepass")[:share].decode("utf-8", "ignore") for text in results
    ]
