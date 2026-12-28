"""Wait until a system is really idle before the next arm of a comparison begins."""

from velopt.measurement.idle_between_arms.optimized import (
    StillBusy,
    wait_until_idle,
    wait_until_idle_async,
)

__all__ = ["StillBusy", "wait_until_idle", "wait_until_idle_async"]
