"""Change to another source before the first item, never in the middle of an answer."""

from velopt.reliability.first_byte_fallback.optimized import (
    AsyncFallbackStream,
    FallbackStream,
    NoSource,
    stream_with_fallback,
    stream_with_fallback_async,
)

__all__ = [
    "AsyncFallbackStream",
    "FallbackStream",
    "NoSource",
    "stream_with_fallback",
    "stream_with_fallback_async",
]
