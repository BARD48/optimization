"""A fingerprint of settings that does not change when a program gets a new option."""

from velopt.caching.stable_fingerprint.optimized import (
    Fingerprint,
    canonical,
    check_declaration,
)

__all__ = ["Fingerprint", "canonical", "check_declaration"]
