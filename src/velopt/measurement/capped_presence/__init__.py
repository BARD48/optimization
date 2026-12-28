"""How many different users were active, without keeping who they are."""

from velopt.measurement.capped_presence.optimized import Presence, PresenceCounter

__all__ = ["Presence", "PresenceCounter"]
