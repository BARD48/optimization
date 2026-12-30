"""Send telemetry from a bounded buffer that never holds up the service."""

from velopt.reliability.bounded_telemetry.optimized import TelemetryBuffer

__all__ = ["TelemetryBuffer"]
