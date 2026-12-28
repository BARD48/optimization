"""Word counts of a conversation, asked for after each new message."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.caching.rolling_prefix import PrefixSummary
from velopt.caching.rolling_prefix.baseline import WholeSummary

Count = Callable[[Sequence[str]], Counter[str]]


@dataclass(frozen=True)
class Outcome:
    counts: list[tuple[int, int]]  # words, different words
    processed: int


def merge(first: Counter[str], second: Counter[str]) -> Counter[str]:
    result = first.copy()
    result.update(second)
    return result


def _with(make: Callable[[Count], Any]) -> Callable[[list[str]], Outcome]:
    def run(messages: list[str]) -> Outcome:
        processed = 0

        def count(part: Sequence[str]) -> Counter[str]:
            nonlocal processed
            processed += len(part)
            words: Counter[str] = Counter()
            for message in part:
                words.update(word.strip(".").lower() for word in message.split())
            return words

        summary, counts = make(count), []
        for length in range(1, len(messages) + 1):
            words = summary.of(messages[:length])
            counts.append((words.total(), len(words)))
        return Outcome(counts, processed)

    return run


SUITE = Suite(
    technique="caching.rolling_prefix",
    variants=(
        Variant("whole history", _with(WholeSummary)),
        Variant("new end only", _with(lambda s: PrefixSummary(s, merge, encode=str.encode))),
    ),
    datasets={
        "small": lambda: [text(100, seed=number) for number in range(15)],
        "medium": lambda: [text(100, seed=number) for number in range(60)],
        "large": lambda: [text(100, seed=number) for number in range(100)],
    },
    equivalent=lambda expected, result: expected.counts == result.counts,
    observe=lambda r: {"messages_processed": r.processed},
    notes="one summary after each message; combining two word counts is part of the cost",
)
