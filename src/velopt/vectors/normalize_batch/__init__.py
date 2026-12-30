"""Scale vectors to length one without a Python step for each square."""

from velopt.vectors.normalize_batch.optimized import normalize, normalize_batch

__all__ = ["normalize", "normalize_batch"]
