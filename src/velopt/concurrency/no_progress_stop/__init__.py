"""Stop an iterative search when its rounds bring nothing new."""

from velopt.concurrency.no_progress_stop.optimized import (
    NextStep,
    NoveltyGate,
    RoundReport,
    same_words,
)

__all__ = ["NextStep", "NoveltyGate", "RoundReport", "same_words"]
