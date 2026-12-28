"""Switch to a stronger option in the middle of a run, and keep what the run has found."""

from velopt.concurrency.escalate_in_place.optimized import Escalation, Escalator, StepReport

__all__ = ["Escalation", "Escalator", "StepReport"]
