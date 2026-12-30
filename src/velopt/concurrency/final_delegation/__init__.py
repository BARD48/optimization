"""The result of a delegated step is the answer: stream it out instead of writing it again."""

from velopt.concurrency.final_delegation.optimized import (
    AnswerBroken,
    Delegation,
    Entry,
    NoAnswer,
    NothingFound,
    coordinate,
)

__all__ = ["AnswerBroken", "Delegation", "Entry", "NoAnswer", "NothingFound", "coordinate"]
