"""Read server-sent events (``text/event-stream``) from chunks that end anywhere."""

from velopt.io.event_stream.optimized import Event, EventStreamParser, EventTooLarge

__all__ = ["Event", "EventStreamParser", "EventTooLarge"]
