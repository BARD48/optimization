"""Apply repairs in one forward pass that cannot loop."""

from velopt.indexing.forward_replace.optimized import Repair, replace_forward

__all__ = ["Repair", "replace_forward"]
