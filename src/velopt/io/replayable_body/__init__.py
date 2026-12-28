"""Hold a small body so that it can be sent again, and let a large one stream through once."""

from velopt.io.replayable_body.optimized import BodyNotReplayable, ReadableBody, ReplayableBody

__all__ = ["BodyNotReplayable", "ReadableBody", "ReplayableBody"]
