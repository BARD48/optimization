"""Decode a JSON object and pack its one huge array of numbers on the way."""

from velopt.serialization.splice_large_member.optimized import loads_spliced

__all__ = ["loads_spliced"]
