"""Experiment: reproduce, without text, halves that were rounded on their way through text."""

from experiments.vectors.half_precision_exact.optimized import half_direct, half_like_text

__all__ = ["half_direct", "half_like_text"]
