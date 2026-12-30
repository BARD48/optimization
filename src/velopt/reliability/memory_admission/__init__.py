"""Admit jobs by the bytes they need instead of by their number."""

from velopt.reliability.memory_admission.optimized import BudgetFull, MemoryBudget, Reservation

__all__ = ["BudgetFull", "MemoryBudget", "Reservation"]
