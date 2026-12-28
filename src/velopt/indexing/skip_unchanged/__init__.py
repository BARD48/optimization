"""Skip inputs whose content and processor are the same as in the last successful run."""

from velopt.indexing.skip_unchanged.optimized import Manifest, RunReport

__all__ = ["Manifest", "RunReport"]
