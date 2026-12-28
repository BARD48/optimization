"""Skip an expensive stage for weak inputs, at a rate of misses that was measured beforehand."""

from velopt.indexing.calibrated_gate.optimized import Calibration, Gate, choose_threshold

__all__ = ["Calibration", "Gate", "choose_threshold"]
