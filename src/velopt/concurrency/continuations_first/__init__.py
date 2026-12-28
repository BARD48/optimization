"""A gate that refuses new jobs when full, and never a later step of a job it has let in."""

from velopt.concurrency.continuations_first.optimized import Admission, AdmissionGate, GateFull

__all__ = ["Admission", "AdmissionGate", "GateFull"]
