"""Read the trailer of a stream without keeping the stream."""

from velopt.serialization.tail_reader.optimized import TailBuffer, TailTooShort

__all__ = ["TailBuffer", "TailTooShort"]
