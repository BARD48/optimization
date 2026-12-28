"""Let an automatic comparison pass only if the comparison took place, completely."""

from velopt.measurement.fail_closed_gate.optimized import GateDecision, MetricLimit, decide

__all__ = ["GateDecision", "MetricLimit", "decide"]
