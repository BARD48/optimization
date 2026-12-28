"""How late an event loop runs its callbacks: the stall that request averages hide."""

from velopt.measurement.loop_lag.optimized import LagSummary, LoopLagProbe

__all__ = ["LagSummary", "LoopLagProbe"]
