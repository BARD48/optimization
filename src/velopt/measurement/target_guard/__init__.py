"""Load and fault tools that only start against a target known to be disposable."""

from velopt.measurement.target_guard.optimized import (
    DisposableTarget,
    TargetRefused,
    require_disposable,
)

__all__ = ["DisposableTarget", "TargetRefused", "require_disposable"]
