"""Stop an iterative search when a few rounds in a row have brought nothing new.

Searches that go round by round, with wider terms or from the last finds onwards, usually have a
fixed number of rounds. Most of the time the last rounds only find again what is known. So look at
what each round really adds, and let that decide.
"""

from __future__ import annotations

import re
import unicodedata
from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from hashlib import blake2b
from typing import Generic, TypeVar

T = TypeVar("T")

# Numbers with sign and separators, words, and signs that carry meaning such as + # % / =.
_TOKEN = re.compile(r"(?<!\w)[+\-−]?\d+(?:[.,:]\d+)*|\w+|[^\w\s.,;:!?'\"()\[\]{}<>…–—‘’“”\-]")


def same_words(text: str) -> str:
    """A form in which two texts are equal if they differ only in case, spacing and punctuation.

    Numbers keep their sign and separators, so 3.5, 35 and -3.5 stay three different things.
    """
    words = _TOKEN.findall(unicodedata.normalize("NFC", text).casefold())
    return " ".join(words) if words else text.strip()


class NextStep(Enum):
    GO_ON = "go on"
    CHANGE = "change the strategy"
    STOP = "stop"


@dataclass(frozen=True)
class RoundReport:
    """What one round brought and what to do next. ``reason`` says why, for a log."""

    step: NextStep
    reason: str
    new: int
    #: Different results of this round that were known before.
    known: int


class NoveltyGate(Generic[T]):
    """Counts the new results of each round and says whether another one is worth it.

    A round with fewer than ``least_new`` new results is empty. After ``patience`` empty rounds in a
    row the answer is ``CHANGE``, for as many times as there are ``changes``, and then ``STOP``.
    After ``most_rounds`` it is ``STOP`` in any case. The gate speaks after a round, so there is
    always at least one.

    Results are compared by a digest of ``normal(result)``. The order within a round does not
    matter. At most ``remember`` digests are kept; the one that was not seen for the longest time
    goes first, and if its result comes back it counts as new: that can cost a round, but never ends
    the search too early. Not thread-safe: one gate belongs to one search.
    """

    def __init__(
        self,
        *,
        patience: int = 2,
        least_new: int = 1,
        changes: int = 0,
        most_rounds: int | None = None,
        remember: int = 100_000,
        normal: Callable[[T], str] = same_words,  # type: ignore[assignment]
    ) -> None:
        if patience < 1 or least_new < 1 or changes < 0 or remember < 1:
            raise ValueError(
                "patience, least_new and remember must be at least 1, changes at least 0"
            )
        if most_rounds is not None and most_rounds < 1:
            raise ValueError("most_rounds must be at least 1")
        self._patience, self._least_new, self._changes = patience, least_new, changes
        self._most_rounds, self._remember, self._normal = most_rounds, remember, normal
        self._seen: OrderedDict[bytes, None] = OrderedDict()
        self._empty = 0
        self.rounds = 0

    def round(self, results: Iterable[T]) -> RoundReport:
        """Take in the results of one round."""
        digests = {
            blake2b(self._normal(result).encode("utf-8", "surrogatepass"), digest_size=16).digest()
            for result in results
        }
        new = 0
        for digest in digests:
            new += digest not in self._seen
            self._seen[digest] = None
            self._seen.move_to_end(digest)
        while len(self._seen) > self._remember:
            self._seen.popitem(last=False)
        self.rounds += 1
        self._empty = 0 if new >= self._least_new else self._empty + 1
        step, reason = self._decide(new)
        return RoundReport(step, reason, new, len(digests) - new)

    def _decide(self, new: int) -> tuple[NextStep, str]:
        if self._most_rounds is not None and self.rounds >= self._most_rounds:
            return NextStep.STOP, f"the limit of {self._most_rounds} rounds is reached"
        if not self._empty:
            return NextStep.GO_ON, f"{new} new results"
        if self._empty < self._patience:
            return NextStep.GO_ON, f"{new} new results, empty round {self._empty}"
        if self._changes:
            self._changes -= 1
            self._empty = 0
            return NextStep.CHANGE, f"{self._patience} empty rounds in a row"
        return NextStep.STOP, f"{self._patience} empty rounds in a row"
