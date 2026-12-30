"""Reuse an answer for a question that is worded a little differently, if a judge agrees.

Similar is not the same: "enable the lock" and "disable the lock" are nearly equal as texts and
opposite in meaning. So similarity only finds a candidate here and never decides. Hard rules
refuse it if numbers, symbols, negations or opposite words differ; then a judge, which you supply,
must say yes. In every other case the result is a miss.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from collections import OrderedDict
from collections.abc import Callable, Iterable
from typing import Any, Generic, NamedTuple, TypeVar

A = TypeVar("A")

NEGATIONS = frozenset(
    ["not", "no", "never", "without", "none", "nothing", "neither", "nor", "except", "unless"]
)
OPPOSITES = (
    ("enable", "disable"),
    ("on", "off"),
    ("open", "close"),
    ("start", "stop"),
    ("add", "remove"),
    ("allow", "deny"),
    ("increase", "decrease"),
    ("before", "after"),
    ("first", "last"),
    ("more", "less"),
    ("maximum", "minimum"),
    ("buy", "sell"),
    ("import", "export"),
    ("in", "out"),
    ("up", "down"),
    ("left", "right"),
    ("true", "false"),
    ("with", "without"),
)
NUMBER_WORDS = frozenset(
    [
        *("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"),
        *("eleven", "twelve", "half", "double"),
    ]
)

_WORDS = re.compile(r"\d+(?:[.,:]\d+)*|[^\W\d_]+")
_SYMBOLS = re.compile(r"[^\w\s.,;:?!'\"()]")


class _Question(NamedTuple):
    facts: tuple[object, ...]  # must be equal for two questions to be the same
    pieces: frozenset[str]  # what the similarity is computed from


def normalised(question: str) -> str:
    """Without differences that never matter: case, spacing, and marks at the end."""
    text = unicodedata.normalize("NFC", question).casefold().replace("\u2019", "'")
    return " ".join(text.split()).rstrip(" .?!")


class GatedAnswers(Generic[A]):
    """Up to ``max_entries`` answers, found by equal or, behind the gates, by similar questions.

    ``judge(new, known)`` gets two normalised questions that passed the rules and says whether they
    ask for the same thing. It is asked at most once per lookup. Without a judge, or if it raises
    an :class:`Exception`, the answer is no. The word lists are English; pass your own for another
    language. All questions of one object must belong to one scope: the same tenant, permissions
    and settings. Thread-safe; the judge runs outside the lock.
    """

    def __init__(
        self,
        judge: Callable[[str, str], bool] | None = None,
        *,
        threshold: float = 0.5,
        negations: Iterable[str] = NEGATIONS,
        opposites: Iterable[tuple[str, str]] = OPPOSITES,
        number_words: Iterable[str] = NUMBER_WORDS,
        max_entries: int = 1000,
    ) -> None:
        if not 0 < threshold <= 1:
            raise ValueError("threshold must be above 0 and at most 1")
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._judge = judge
        self._threshold = threshold
        self._negations = frozenset(negations)
        self._opposites = tuple(opposites)
        self._number_words = frozenset(number_words)
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, tuple[A, _Question]] = OrderedDict()
        self._counts = {"equal": 0, "similar": 0, "judge_said_no": 0, "misses": 0}

    def get(self, question: str, default: Any = None) -> A | Any:
        """The answer to this question, or to one the gates accept as the same, or ``default``."""
        text = normalised(question)
        with self._lock:
            if text in self._entries:
                self._entries.move_to_end(text)
                self._counts["equal"] += 1
                return self._entries[text][0]
            known = list(self._entries.items()) if self._judge is not None else []
        asked = self._read(text)
        best, candidate = self._threshold, None
        for other, (answer, facts) in known:
            if facts.facts == asked.facts:
                near = _similarity(asked.pieces, facts.pieces)
                if near >= best:
                    best, candidate = near, (other, answer)
        same = candidate is not None and self._agrees(text, candidate[0])
        with self._lock:
            self._counts["similar" if same else "misses"] += 1
            self._counts["judge_said_no"] += candidate is not None and not same
        return candidate[1] if candidate is not None and same else default

    def set(self, question: str, answer: A) -> None:
        """Store the answer to ``question``."""
        text = normalised(question)
        entry = (answer, self._read(text))
        with self._lock:
            self._entries[text] = entry
            self._entries.move_to_end(text)
            if len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def stats(self) -> dict[str, int]:
        """Entries now; lookups by outcome. ``judge_said_no`` ones are among the misses."""
        with self._lock:
            return {"entries": len(self._entries), **self._counts}

    def _agrees(self, asked: str, known: str) -> bool:
        try:
            return self._judge is not None and self._judge(asked, known) is True
        except Exception:
            return False

    def _read(self, text: str) -> _Question:
        plain = text.replace("cannot", "can not").replace("n't", " not")
        words = _WORDS.findall(plain)
        present = frozenset(words)
        facts = (
            # In their order: "from 5 to 10" is not "from 10 to 5".
            tuple(w for w in words if w[0].isdigit() or w in self._number_words),
            tuple(_SYMBOLS.findall(plain)),
            sum(word in self._negations for word in words),
            tuple((a in present, b in present) for a, b in self._opposites),
        )
        joined = f"  {' '.join(words)}  "
        return _Question(facts, frozenset(joined[i : i + 3] for i in range(len(joined) - 2)))


def _similarity(one: frozenset[str], other: frozenset[str]) -> float:
    """The share of three-letter pieces that two texts have in common, from 0 to 1."""
    common = len(one & other)
    return common / (len(one) + len(other) - common)
