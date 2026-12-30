"""Ask the C library to give free heap memory back after a peak, or avoid the peak."""

from experiments.memory.heap_trim.optimized import (
    in_chunks,
    run_and_trim,
    trim_heap,
    trim_unavailable,
)

__all__ = ["in_chunks", "run_and_trim", "trim_heap", "trim_unavailable"]
