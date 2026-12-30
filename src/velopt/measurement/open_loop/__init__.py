"""Load that arrives on a schedule, so that a stall of the server shows in the latencies."""

from velopt.measurement.open_loop.optimized import LoadResult, run_closed_loop, run_open_loop

__all__ = ["LoadResult", "run_closed_loop", "run_open_loop"]
