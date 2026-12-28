"""The usual way: the counter's value divided by the number of requests."""

from __future__ import annotations


def cost_per_request(used: float, requests: float) -> float:
    """Everything used since the start over every request, failed ones too; 0 without any."""
    return used / requests if requests else 0.0
