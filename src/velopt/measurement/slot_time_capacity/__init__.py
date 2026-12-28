"""Compute what a system can serve at most from how long each request holds its scarce slots."""

from velopt.measurement.slot_time_capacity.optimized import (
    HeldSlots,
    SlotCapacity,
    capacity_from_slots,
)

__all__ = ["HeldSlots", "SlotCapacity", "capacity_from_slots"]
