"""Separate limits for light and heavy jobs, with a second chance for wrong guesses."""

from velopt.concurrency.two_lanes.optimized import TooHeavy, TwoLanes

__all__ = ["TooHeavy", "TwoLanes"]
