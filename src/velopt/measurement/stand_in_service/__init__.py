"""A local stand-in for a remote service, with its latency, its limits and its failures."""

from velopt.measurement.stand_in_service.optimized import (
    ServiceCounts,
    ServiceReply,
    StandInService,
)

__all__ = ["ServiceCounts", "ServiceReply", "StandInService"]
