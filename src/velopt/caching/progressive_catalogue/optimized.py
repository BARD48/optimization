"""A catalogue that is sent in two steps: every name always, details where they are needed.

A receiver that has to choose among many options (commands, tools, report types) needs to know that
each of them exists. It needs the full description only of the few it is going to use. So the names
always go along, the details of those that the request mentions as well, and the rest can be looked
up by name.
"""

from __future__ import annotations

import difflib
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

_HUMP = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_WORD = re.compile(r"[^\W_]+")
_LONGEST_NAME = 200  # of a name that is looked up; comparing takes time


def _words(text: str) -> tuple[str, ...]:
    """``sendMail``, ``send_mail`` and ``Send mail`` are the same words."""
    spaced = _HUMP.sub(" ", unicodedata.normalize("NFKC", text))
    return tuple(_WORD.findall(spaced.casefold()))


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


@dataclass(frozen=True, slots=True)
class Option:
    """One entry. ``details`` is anything JSON can hold, ``also`` other phrases that mean it."""

    name: str
    details: Any
    also: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Selection:
    """What to send: ``payload`` is the JSON object ``{"names": [...], "details": {...}}``."""

    chosen: tuple[str, ...]
    #: ``True`` if every entry is there with its details.
    whole: bool
    payload: bytes


@dataclass(frozen=True, slots=True)
class Lookup:
    """The answer for one name. If there is no such entry, ``suggestions`` has similar names."""

    asked: str
    option: Option | None
    suggestions: tuple[str, ...] = ()


class Catalogue:
    """Chooses which entries go out with their details. Equal requests get equal bytes.

    If the whole catalogue takes at most ``whole_below`` bytes, all of it is always sent. Otherwise
    at most ``max_details`` entries have details. The catalogue does not change after it was made,
    so it may be used from any thread or task.
    """

    def __init__(
        self, options: Iterable[Option], *, whole_below: int = 4096, max_details: int = 20
    ) -> None:
        if whole_below < 0 or max_details < 0:
            raise ValueError("whole_below and max_details must not be negative")
        self._options = list(options)
        self._place = {option.name: place for place, option in enumerate(self._options)}
        if len(self._place) != len(self._options):
            raise ValueError("two entries have the same name")
        self._max_details = max_details
        self._head = f'{{"names":{_json([option.name for option in self._options])},"details":{{'
        self._details = [f"{_json(o.name)}:{_json(o.details)}" for o in self._options]
        # Each phrase is a set of words; an entry is mentioned when all words of a phrase occur.
        self._phrases: list[tuple[int, int]] = []  # (place of the entry, number of words)
        self._with_word: dict[str, list[int]] = {}
        self._by_words: dict[str, list[str]] = {}
        for place, option in enumerate(self._options):
            self._by_words.setdefault(" ".join(_words(option.name)), []).append(option.name)
            for phrase in (option.name, *option.also):
                words = set(_words(phrase))
                for word in words:
                    self._with_word.setdefault(word, []).append(len(self._phrases))
                self._phrases.append((place, len(words)))
        everything = self._selection(range(len(self._options)))
        self._whole = everything if len(everything.payload) <= whole_below else None

    def select(self, request: str, *, looked_up: Iterable[str] = ()) -> Selection:
        """All names, and the details of the entries that ``request`` mentions.

        ``looked_up`` are names that were asked for earlier in the same conversation, the latest
        one last; unknown ones are ignored. If there are too many entries, those looked up last
        come first, then those mentioned with the most words, then the order of the catalogue.
        """
        if self._whole is not None:
            return self._whole
        found = Counter(p for word in set(_words(request)) for p in self._with_word.get(word, ()))
        mentioned: dict[int, int] = {}
        for phrase, count in found.items():
            place, size = self._phrases[phrase]
            if count == size:
                mentioned[place] = max(size, mentioned.get(place, 0))
        asked = [self._place[name] for name in looked_up if name in self._place]
        ranked = [
            *reversed(asked),
            *sorted(mentioned, key=lambda place: (-mentioned[place], place)),
        ]
        return self._selection(sorted(list(dict.fromkeys(ranked))[: self._max_details]))

    def lookup(self, name: str) -> Lookup:
        """The entry of this name, however its words are joined, or else similar names."""
        if name in self._place:
            return Lookup(name, self._options[self._place[name]])
        words = _words(name[:_LONGEST_NAME])
        spoken = " ".join(words)
        same = self._by_words.get(spoken, []) if words else []
        if len(same) == 1 and len(name) <= _LONGEST_NAME:
            return Lookup(name, self._options[self._place[same[0]]])
        close = difflib.get_close_matches(spoken, self._by_words, n=3, cutoff=0.6)
        similar = [*same, *(found for key in close for found in self._by_words[key])]
        shared = Counter(
            self._phrases[p][0] for word in set(words) for p in self._with_word.get(word, ())
        )
        by_words = sorted(shared, key=lambda place: (-shared[place], place))
        similar += [self._options[place].name for place in by_words]
        return Lookup(name, None, tuple(dict.fromkeys(similar))[:5])

    def _selection(self, places: Iterable[int]) -> Selection:
        chosen = list(places)
        payload = f"{self._head}{','.join([self._details[place] for place in chosen])}}}}}"
        names = tuple([self._options[place].name for place in chosen])
        return Selection(names, len(chosen) == len(self._options), payload.encode())
