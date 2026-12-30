"""Heavy work beside the event loop, in threads or processes, with a limit of its own."""

from velopt.concurrency.off_loop.optimized import HeavyPool, HeavyPoolBusy, run_heavy

__all__ = ["HeavyPool", "HeavyPoolBusy", "run_heavy"]
