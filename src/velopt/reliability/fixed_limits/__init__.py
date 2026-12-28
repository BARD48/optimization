"""Settings that options of a request may change, except for limits, which they can only tighten."""

from velopt.reliability.fixed_limits.optimized import (
    OptionRefused,
    fixed,
    merge_options,
    only_down,
    only_up,
)

__all__ = ["OptionRefused", "fixed", "merge_options", "only_down", "only_up"]
