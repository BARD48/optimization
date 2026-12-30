"""Give every arm of a comparison the same data to start from, and prove it."""

from velopt.measurement.arm_state_reset.optimized import (
    ArmState,
    StateDiffers,
    fresh_state,
    state_digest,
)

__all__ = ["ArmState", "StateDiffers", "fresh_state", "state_digest"]
