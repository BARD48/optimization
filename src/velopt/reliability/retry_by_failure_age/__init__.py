"""Try a quick failure once more, and take a slow one as a sign of overload."""

from velopt.reliability.retry_by_failure_age.optimized import (
    retry_quick_failures,
    retry_quick_failures_async,
)

__all__ = ["retry_quick_failures", "retry_quick_failures_async"]
