"""A text that arrives in small pieces and is checked after each of them."""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.documents.incremental_blocks import baseline, optimized

_WORD = re.compile(r"\w+")


def doubled_words(block: str) -> int:
    """A typical small check: words written twice in a row."""
    found = _WORD.findall(block.lower())
    return sum(a == b for a, b in pairwise(found))


@dataclass(frozen=True)
class Outcome:
    """Number of blocks and of findings after every piece, and the characters checked for it."""

    steps: list[tuple[int, int]]
    checked_characters: int


def document(blocks: int, seed: int = 1) -> str:
    draw, parts = random.Random(seed), []
    for number in range(blocks):
        words = text(draw.randrange(20, 60), seed + number)
        if number % 5 == 4:
            half = len(words) // 2
            words = f"```text\n{words[:half]}\n\n{words[half:]}\n```"
        parts.append(words)
    return "\n\n".join(parts)


def _pieces(whole: str, size: int = 12) -> list[str]:
    return [whole[at : at + size] for at in range(0, len(whole), size)]


def _with(checker: Callable[..., Any]) -> Callable[[list[str]], Outcome]:
    def run(pieces: list[str]) -> Outcome:
        blocks, so_far, steps = checker(doubled_words), "", []
        for piece in pieces:
            so_far += piece
            verdicts = blocks.update(so_far)
            steps.append((len(verdicts), sum(verdicts)))
        return Outcome(steps, blocks.checked_characters)

    return run


SUITE = Suite(
    technique="documents.incremental_blocks",
    variants=(
        Variant("whole text each time", _with(baseline.BlockChecker)),
        Variant("open block only", _with(optimized.BlockChecker)),
    ),
    datasets={
        "small": lambda: _pieces(document(4)),
        "medium": lambda: _pieces(document(12)),
        "large": lambda: _pieces(document(30)),
    },
    equivalent=lambda expected, result: expected.steps == result.steps,
    observe=lambda outcome: {
        "steps": len(outcome.steps),
        "checked_characters": outcome.checked_characters,
    },
    notes="the verdicts after every single piece are compared, not only the last ones",
)
