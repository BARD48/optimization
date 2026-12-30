"""Generated texts of which one falls into a loop: read to the limit, or stop at the loop."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.documents.repetition_stop import baseline, optimized

GuardedText = optimized.GuardedText


def looping(before: int, passage: str, limit: int) -> str:
    """``before`` words, then one passage again and again up to ``limit`` characters."""
    start = text(before)
    return (start + passage * (limit // len(passage) + 1))[:limit]


def _texts(limit: int) -> list[str]:
    ordinary = [text(limit // 4, seed)[:limit] for seed in (2, 3)]
    passage = " The table continues on the next page.\n| a | b |\n"
    return [ordinary[0], looping(limit // 40, passage, limit), ordinary[1]]


def chunks(whole: str, size: int = 5) -> Iterator[str]:
    """Stands for a model that produces a few characters at a time."""
    for at in range(0, len(whole), size):
        yield whole[at : at + size]


def _with(read: Callable[[Iterable[str]], GuardedText]) -> Callable[[list[str]], list[GuardedText]]:
    return lambda texts: [read(chunks(whole)) for whole in texts]


def only_repeats_lost(expected: list[GuardedText], result: list[GuardedText]) -> bool:
    """A text without a loop is whole. Of the other, only further copies may be missing."""
    for full, kept in zip(expected, result, strict=True):
        if kept.loop is None:
            if kept.text != full.text:
                return False
            continue
        start, period = kept.loop.start, kept.loop.period
        passage = full.text[start : start + period]
        copies = passage * (len(full.text) // period + 1)
        rest = full.text[start:]
        if kept.text != full.text[: start + period] or rest != copies[: len(rest)]:
            return False
    return True


SUITE = Suite(
    technique="documents.repetition_stop",
    variants=(
        Variant("read to the end", _with(baseline.read_all)),
        Variant("stop at the loop", _with(optimized.read_until_loop)),
    ),
    datasets={
        "small": lambda: _texts(4_000),
        "medium": lambda: _texts(20_000),
        "large": lambda: _texts(100_000),
    },
    equivalent=only_repeats_lost,
    observe=lambda results: {
        "characters_read": sum(result.characters_read for result in results),
        "loops": sum(result.loop is not None for result in results),
    },
    time_is_secondary=True,
    notes="the generator here is free, so only the guard's own cost shows in the time;"
    " with a real model every character read has a price",
)
