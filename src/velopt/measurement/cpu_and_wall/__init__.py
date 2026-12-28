"""Wall time and CPU time of a call, over enough loops for both clocks to mean something."""

from velopt.measurement.cpu_and_wall.optimized import Timing, cpu_clock_step, loops_for, measure

__all__ = ["Timing", "cpu_clock_step", "loops_for", "measure"]
