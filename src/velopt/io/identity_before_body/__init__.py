"""Decide from the headers who may send a body, before reading it."""

from velopt.io.identity_before_body.optimized import BodyRejected, head_gate

__all__ = ["BodyRejected", "head_gate"]
