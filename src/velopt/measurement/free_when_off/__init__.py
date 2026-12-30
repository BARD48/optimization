"""Trace spans that build nothing while nobody exports them."""

from velopt.measurement.free_when_off.optimized import SpanRecord, Tracer

__all__ = ["SpanRecord", "Tracer"]
