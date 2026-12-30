"""A relay that starts a heavy local service with the first request and stops it after idling."""

from velopt.reliability.on_demand_service.optimized import (
    HTTP_UNAVAILABLE,
    OnDemandService,
    ServiceUnavailable,
)

__all__ = ["HTTP_UNAVAILABLE", "OnDemandService", "ServiceUnavailable"]
