"""A cache whose popular entries cannot be pushed out by things that are asked for once."""

from velopt.caching.frequency_admission.optimized import FrequencyCache

__all__ = ["FrequencyCache"]
