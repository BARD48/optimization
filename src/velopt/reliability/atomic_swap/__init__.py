"""Replace a file or folder with a new version that is complete, or not at all."""

from velopt.reliability.atomic_swap.optimized import NotVerified, build_and_swap, recover_swap

__all__ = ["NotVerified", "build_and_swap", "recover_swap"]
