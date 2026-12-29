"""Restore the accents and other special letters of a query from the collection itself.

A folded search finds "resume" and "résumé" alike, but stages that depend on exact spelling get a
damaged query. The texts know how their words are written. A map from the folded form of a word to
its spellings, with counts, answers that in a dictionary look-up.

A spelling is evidence about a text. Counts from texts the caller may not read would tell the caller
that such a word exists. So the map counts per scope, and a query names the scopes it may read.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from collections import Counter
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass

# Letters that Unicode decomposition does not split into a base letter and a mark.
_UNSPLIT = str.maketrans(
    {
        "ı": "i", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "ħ": "h", "ŧ": "t",
        "ß": "ss", "æ": "ae", "œ": "oe", "þ": "th",
    }
)  # fmt: skip
_MARKS = re.compile("[\u0300-\u036f]")
_WORD = re.compile("(?:[^\\W_][\u0300-\u036f]*)+")

Fold = Callable[[str], str]


def fold_letters(word: str) -> str:
    """``word`` in lower case without accents, with stroked and joined letters written out.

    Only the general combining marks (U+0300 to U+036F) are removed, so scripts whose vowel signs
    are marks of their own keep them.
    """
    bare = _MARKS.sub("", unicodedata.normalize("NFD", word))
    return unicodedata.normalize("NFC", bare).lower().translate(_UNSPLIT)


def lower_letters(word: str) -> str:
    """``str.lower``, except that a dotted capital I becomes a plain "i" without a second mark."""
    return word.replace("\u0130", "i").lower()


@dataclass(frozen=True, slots=True)
class Restored:
    """``spelled`` is for stages that depend on spelling, ``folded`` for the folded stage."""

    spelled: str
    folded: str
    changed: tuple[tuple[str, str], ...]  #: (word as typed, word as restored)


def _words(text: str, lower: Fold) -> list[str]:
    return [lower(word) for word in _WORD.findall(unicodedata.normalize("NFC", text))]


def _check(min_count: int, min_share: float) -> None:
    if min_count < 1:
        raise ValueError("min_count must be at least 1")
    if not 0.5 < min_share <= 1:
        raise ValueError("min_share must be above 0.5 and at most 1")


def _with_case_of(typed: str, spelling: str, upper: Fold) -> str:
    if typed == typed.lower():
        return spelling
    if len(typed) == len(spelling):
        return "".join(
            upper(new) if old.isupper() else new for old, new in zip(typed, spelling, strict=True)
        )
    if typed.isupper() and len(typed) > 1:
        return upper(spelling)
    return upper(spelling[:1]) + spelling[1:] if typed[0].isupper() else spelling


def _restore(
    query: str,
    spellings_of: Callable[[set[str]], dict[str, Counter[str]]],
    fold: Fold,
    lower: Fold,
    upper: Fold,
    min_count: int,
    min_share: float,
) -> Restored:
    text = unicodedata.normalize("NFC", query)
    words = _WORD.findall(text)
    folded = _WORD.sub(lambda found: fold(found[0]), text)
    # One special letter shows that the writer can type them: leave the whole query alone.
    if not words or any(fold(word) != word.lower() for word in words):
        return Restored(query, folded, ())
    evidence = spellings_of({fold(word) for word in words})
    changed: list[tuple[str, str]] = []

    def choose(found: re.Match[str]) -> str:
        typed = found[0]
        seen = evidence.get(fold(typed))
        if not seen:
            return typed
        best, count = max(seen.items(), key=lambda item: item[1])
        if count < min_count or count < min_share * sum(seen.values()) or best == lower(typed):
            return typed
        written = _with_case_of(typed, best, upper)
        if written != typed:
            changed.append((typed, written))
        return written

    spelled = _WORD.sub(choose, text)
    return Restored(spelled if changed else query, folded, tuple(changed))


class SpellingMap:
    """Spellings of each folded word, counted as the number of documents, per scope.

    A *scope* is a group of documents that the same readers may read: a tenant, a shelf, "public".
    Every reader of a scope must be allowed to read all of it. If rights are finer than that, use
    :func:`restore_from_sample`.

    ``fold`` maps a word to its folded form and must ignore case. ``lower`` and ``upper`` change
    case; pass your own for a language whose rules differ, such as one with a dotless i.

    A lock guards every method, so threads may share a map.
    """

    def __init__(
        self,
        *,
        fold: Fold = fold_letters,
        lower: Fold = lower_letters,
        upper: Fold = str.upper,
    ) -> None:
        self._fold, self._lower, self._upper = fold, lower, upper
        self._counts: dict[Hashable, dict[str, Counter[str]]] = {}
        self._documents: dict[Hashable, tuple[Hashable, tuple[tuple[str, str], ...]]] = {}
        self._lock = threading.Lock()

    def __len__(self) -> int:
        """The number of documents counted."""
        return len(self._documents)

    @property
    def entries(self) -> int:
        """How many (scope, spelling) pairs are held; a measure of the size."""
        with self._lock:
            return sum(len(seen) for words in self._counts.values() for seen in words.values())

    def add(self, key: Hashable, text: str, *, scope: Hashable) -> None:
        """Count the document ``key``. A document that was added before is replaced."""
        pairs = tuple((self._fold(word), word) for word in set(_words(text, self._lower)))
        with self._lock:
            self._discard(key)
            words = self._counts.setdefault(scope, {})
            for folded, spelling in pairs:
                words.setdefault(folded, Counter())[spelling] += 1
            self._documents[key] = (scope, pairs)

    def remove(self, key: Hashable) -> None:
        """Take the document out of the counts. An unknown key is ignored."""
        with self._lock:
            self._discard(key)

    def _discard(self, key: Hashable) -> None:
        if key not in self._documents:
            return
        scope, pairs = self._documents.pop(key)
        words = self._counts[scope]
        for folded, spelling in pairs:
            seen = words[folded]
            seen[spelling] -= 1
            if not seen[spelling]:
                del seen[spelling]
                if not seen:
                    del words[folded]
        if not words:
            del self._counts[scope]

    def restore(
        self,
        query: str,
        *,
        scopes: Iterable[Hashable],
        min_count: int = 2,
        min_share: float = 0.8,
    ) -> Restored:
        """Spell the words of ``query`` as the documents of ``scopes`` spell them.

        ``scopes`` are all the scopes the caller may read, and nothing else is counted. A word is
        changed only if the query has no special letter at all, and one spelling stands in at least
        ``min_count`` documents and in ``min_share`` of all counts of that folded word. The plain
        spelling is a candidate like any other. Raises ``ValueError`` for impossible limits.
        """
        _check(min_count, min_share)
        readable = set(scopes)

        def spellings_of(wanted: set[str]) -> dict[str, Counter[str]]:
            found: dict[str, Counter[str]] = {}
            with self._lock:
                for scope in readable:
                    words = self._counts.get(scope, {})
                    for folded in wanted & words.keys():
                        found.setdefault(folded, Counter()).update(words[folded])
            return found

        return _restore(
            query, spellings_of, self._fold, self._lower, self._upper, min_count, min_share
        )


def restore_from_sample(
    query: str,
    texts: Iterable[str],
    *,
    max_texts: int = 50,
    fold: Fold = fold_letters,
    lower: Fold = lower_letters,
    upper: Fold = str.upper,
    min_count: int = 2,
    min_share: float = 0.8,
) -> Restored:
    """The same restoration, with a sample of texts as the only evidence.

    Pass texts that *this caller* may read, for example the first hits of the folded search after
    its access filter. Nothing else can show through, and nothing is kept. At most ``max_texts``
    are read; no more are taken from the iterable.
    """
    _check(min_count, min_share)
    if max_texts < 0:
        raise ValueError("max_texts must not be negative")

    def spellings_of(wanted: set[str]) -> dict[str, Counter[str]]:
        found: dict[str, Counter[str]] = {}
        for _, text in zip(range(max_texts), texts, strict=False):
            for spelling in set(_words(text, lower)):
                folded = fold(spelling)
                if folded in wanted:
                    found.setdefault(folded, Counter())[spelling] += 1
        return found

    return _restore(query, spellings_of, fold, lower, upper, min_count, min_share)
