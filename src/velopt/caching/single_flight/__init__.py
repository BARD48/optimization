"""Identical calls that run at the same time share one computation."""

from velopt.caching.single_flight.optimized import SingleFlight, ThreadSingleFlight

__all__ = ["SingleFlight", "ThreadSingleFlight"]
