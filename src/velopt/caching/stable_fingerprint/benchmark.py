"""A store of results over a series of releases of a program.

Each release adds an option, changes a default or changes a value. After each one, every document
is asked for again. Both variants must return the same outputs; they differ in how many of them
had to be computed again.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.stable_fingerprint import baseline, optimized

_ORIGINAL = ("width", "language")
#: What the program did before each later option existed, and which of them do not matter.
_REFERENCES: dict[str, Any] = {"sharpen": False, "dictionary": None, "margin": 0}
_IRRELEVANT = ("workers",)


@dataclass(frozen=True)
class History:
    documents: int
    releases: tuple[Mapping[str, Any], ...]


@dataclass(frozen=True)
class Outcome:
    outputs: tuple[str, ...]
    computed: int
    reused: int


def _history(documents: int, *, used: bool = False) -> History:
    """``used``: whoever updates also turns every new option on, so it really counts."""
    first: dict[str, Any] = {"width": 800, "language": "en"}
    releases = [first]

    def release(**changes: Any) -> None:
        releases.append({**releases[-1], **changes})

    release(sharpen=used)
    release(dictionary="extended" if used else None)
    release(workers=8)
    release(sharpen=True)  # a changed default: the outputs differ now
    release(margin=2 if used else 0)
    release(width=1000)
    return History(documents, tuple(releases))


def _output(settings: Mapping[str, Any], document: int) -> str:
    """Stands for the expensive work. What is absent behaves like its reference."""
    used = {name: settings[name] for name in _ORIGINAL}
    used.update({name: settings.get(name, value) for name, value in _REFERENCES.items()})
    text = json.dumps([document, used], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def _stable(settings: Mapping[str, Any]) -> str:
    declaration = optimized.Fingerprint(
        _ORIGINAL,
        {name: value for name, value in _REFERENCES.items() if name in settings},
        [name for name in _IRRELEVANT if name in settings],
    )
    return declaration.of(settings)


def _replay(digest: Callable[[Mapping[str, Any]], str]) -> Callable[[History], Outcome]:
    def run(history: History) -> Outcome:
        store: dict[tuple[str, int], str] = {}
        outputs: list[str] = []
        computed = 0
        for settings in history.releases:
            key = digest(settings)
            for document in range(history.documents):
                result = store.get((key, document))
                if result is None:
                    result = store[key, document] = _output(settings, document)
                    computed += 1
                outputs.append(result)
        return Outcome(tuple(outputs), computed, len(outputs) - computed)

    return run


SUITE = Suite(
    technique="caching.stable_fingerprint",
    variants=(
        Variant("digest of all settings", _replay(baseline.fingerprint)),
        Variant("stable fingerprint", _replay(_stable)),
    ),
    datasets={
        "small": lambda: _history(20),
        "medium": lambda: _history(200),
        "large": lambda: _history(2000),
        "new-options-used": lambda: _history(200, used=True),
    },
    equivalent=lambda a, b: a.outputs == b.outputs,
    observe=lambda result: {"computed": result.computed, "reused": result.reused},
    time_is_secondary=True,
    notes="seven releases; compare computed. When every new option is used, only the unrelated "
    "one still helps",
)
