"""Health judged from the last N outcomes, with one threshold to fail and another to recover."""

from velopt.reliability.outcome_window.optimized import Health, OutcomeWindow, WindowState

__all__ = ["Health", "OutcomeWindow", "WindowState"]
