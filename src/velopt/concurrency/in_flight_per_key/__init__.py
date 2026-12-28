"""A limit on the requests each user may have under way, with an answer at once when it is full."""

from velopt.concurrency.in_flight_per_key.optimized import PerKeyLimit, TooManyInFlight

__all__ = ["PerKeyLimit", "TooManyInFlight"]
