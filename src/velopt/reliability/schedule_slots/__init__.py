"""One run for each scheduled time, whoever asks, without drift."""

from velopt.reliability.schedule_slots.optimized import SlotClaim, SlotClaimer, slot_at

__all__ = ["SlotClaim", "SlotClaimer", "slot_at"]
