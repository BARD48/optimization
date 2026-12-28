"""The usual way: an answer is reused only for the same question, apart from case and spacing."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any, Generic, TypeVar

from experiments.caching.gated_similarity.optimized import normalised

A = TypeVar("A")


class ExactAnswers(Generic[A]):
    """The last ``max_entries`` answers by normalised question."""

    def __init__(self, *, max_entries: int = 1000) -> None:
        self._max_entries = max_entries
        self._entries: OrderedDict[str, A] = OrderedDict()

    def get(self, question: str, default: Any = None) -> A | Any:
        return self._entries.get(normalised(question), default)

    def set(self, question: str, answer: A) -> None:
        self._entries[normalised(question)] = answer
        if len(self._entries) > self._max_entries:
            self._entries.popitem(last=False)
