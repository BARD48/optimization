"""Build the heavy parts of an answer only for callers that ask for them."""

from velopt.io.opt_in_parts.optimized import RequestedParts, UnknownPart, requested_parts

__all__ = ["RequestedParts", "UnknownPart", "requested_parts"]
