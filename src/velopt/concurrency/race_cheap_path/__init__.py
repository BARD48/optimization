"""Try an uncertain shortcut and the full way at the same time, and take what is certain first."""

from velopt.concurrency.race_cheap_path.optimized import race_verified

__all__ = ["race_verified"]
