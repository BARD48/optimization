"""Gate a change on its difference to a reference that runs in the same session."""

from velopt.measurement.live_reference_gate.optimized import (
    ReferenceVerdict,
    gate_against_reference,
)

__all__ = ["ReferenceVerdict", "gate_against_reference"]
