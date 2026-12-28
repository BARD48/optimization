"""Start slow inputs as soon as they can start, and end them with the work that needs them."""

from velopt.concurrency.early_start.optimized import EarlyInputs, start_early

__all__ = ["EarlyInputs", "start_early"]
