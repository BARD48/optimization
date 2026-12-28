"""Say "still here" on a stream that is silent, so that nobody in between hangs up."""

from velopt.io.stream_heartbeat.optimized import with_heartbeat

__all__ = ["with_heartbeat"]
