"""Compute marked expressions inside streamed text before the reader sees them."""

from velopt.io.inline_operations.optimized import (
    Computed,
    InlineOperations,
    InlineUsage,
    NotComputable,
    arithmetic,
)

__all__ = ["Computed", "InlineOperations", "InlineUsage", "NotComputable", "arithmetic"]
