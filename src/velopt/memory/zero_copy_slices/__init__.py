"""Walk through a large buffer in views instead of copied slices."""

from velopt.memory.zero_copy_slices.optimized import IncompleteFrame, iter_frames, iter_views

__all__ = ["IncompleteFrame", "iter_frames", "iter_views"]
