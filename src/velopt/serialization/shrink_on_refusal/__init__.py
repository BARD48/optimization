"""Cut and send again when a request is refused as too large, and learn from the wrong estimate."""

from velopt.serialization.shrink_on_refusal.optimized import (
    Passage,
    Shrunk,
    SizeRatio,
    SizeRefused,
    send_shrinking,
)

__all__ = ["Passage", "Shrunk", "SizeRatio", "SizeRefused", "send_shrinking"]
