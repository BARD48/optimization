"""Several settings of a final ranking, behind a search that costs far more than the ranking."""

from __future__ import annotations

import hashlib
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.replay_stages.baseline import Rerun
from velopt.measurement.replay_stages.optimized import StageRecorder


@dataclass(frozen=True)
class Experiment:
    questions: int
    settings: int
    hits: int = 20
    effort: int = 20_000  #: bytes hashed for each hit, to stand for a costly search


@dataclass(frozen=True)
class Outcome:
    best: tuple[tuple[str, ...], ...]
    searches: int


def _search(question: str, plan: Experiment) -> list[dict[str, Any]]:
    """Deterministic, so that both ways can be compared; a real search is often not."""
    hits = []
    for number in range(plan.hits):
        digest = hashlib.sha256(f"{question}/{number}".encode() * (plan.effort // 16)).digest()
        hits.append({"id": f"d{number}", "text": digest[0] / 255, "age": digest[1] / 255})
    return hits


def _tune(recorder: StageRecorder | Rerun, plan: Experiment) -> Outcome:
    questions = [f"question {number}" for number in range(plan.questions)]
    best = []
    for setting in range(plan.settings):
        weight = setting / plan.settings
        found = recorder.outputs("search", "1", questions, lambda q: _search(q, plan))
        best.append(
            tuple(
                max(hits, key=lambda hit: hit["text"] - weight * hit["age"])["id"] for hits in found
            )
        )
    return Outcome(tuple(best), recorder.computed)


def _recorded(plan: Experiment) -> Outcome:
    with tempfile.TemporaryDirectory() as folder:  # every run starts without recordings
        return _tune(StageRecorder(folder), plan)


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {"searches": outcome.searches, "settings_compared": len(outcome.best)}


SUITE = Suite(
    technique="measurement.replay_stages",
    variants=(
        Variant("whole pipeline", lambda plan: _tune(Rerun(), plan)),
        Variant("recorded search", _recorded),
    ),
    datasets={
        "small": lambda: Experiment(10, 4),
        "medium": lambda: Experiment(40, 8),
        "large": lambda: Experiment(80, 12),
    },
    equivalent=lambda a, b: a.best == b.best,
    observe=_facts,
    notes="searches: how often the costly early stage ran for all settings together",
)
