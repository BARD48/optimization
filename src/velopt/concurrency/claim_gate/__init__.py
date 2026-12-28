"""Claim new work only while the next stage has room for it."""

from velopt.concurrency.claim_gate.optimized import BacklogGate

__all__ = ["BacklogGate"]
