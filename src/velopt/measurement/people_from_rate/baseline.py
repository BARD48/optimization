"""The usual reading: the load test ran this many clients, so it carries this many people."""

from __future__ import annotations


def people_as_clients(clients: int) -> int:
    """The number of simulated clients, passed off as a number of people."""
    return clients
