"""Recognise repeated payloads by a short digest instead of keeping the payloads."""

from velopt.memory.digest_not_payload.optimized import SeenDigests, canonical_digest

__all__ = ["SeenDigests", "canonical_digest"]
