"""Storing everything against storing what the readers name, and what later questions find."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from experiments.measurement.unread_series import baseline, optimized
from velopt.bench import Suite, Variant

_WORDS = ("http", "queue", "cache", "orders", "worker", "disk", "pool", "login", "search", "mail")


@dataclass(frozen=True)
class Telemetry:
    """The stored names, the readers, what they need, and questions that somebody asks later."""

    stored: tuple[str, ...]
    readers: Mapping[str, str | None]
    needed: frozenset[str]
    later: tuple[str, ...]


@dataclass(frozen=True)
class Kept:
    names: frozenset[str]
    needed: frozenset[str]
    later: tuple[str, ...]


def telemetry(families: int, readers: int, seed: int = 3) -> Telemetry:
    """Histograms, counters and gauges, of which the readers name about a third."""
    rng = random.Random(seed)
    parts: dict[str, tuple[str, ...]] = {}
    for number in range(families):
        base = f"{rng.choice(_WORDS)}_{rng.choice(_WORDS)}_{number}"
        parts[base] = {
            0: tuple(f"{base}_seconds_{part}" for part in ("bucket", "sum", "count")),
            1: (f"{base}_total", f"{base}_created"),
            2: (base,),
        }[number % 3]
    read = rng.sample(sorted(parts), families // 3)
    texts: dict[str, str | None] = {}
    for number in range(readers):
        queries = []
        for base in read[number::readers] + rng.choices(read, k=5):
            name = parts[base][0]
            queries.append(f'sum by (job) (rate({name}{{job="$job",zone=~"a|b"}}[$__interval]))')
        texts[f"dashboard {number}"] = "\\n".join(queries)
    return Telemetry(
        stored=tuple(name for names in parts.values() for name in names),
        readers=texts,
        needed=frozenset(name for base in read for name in parts[base]),
        later=tuple(parts[base][0] for base in rng.choices(sorted(parts), k=100)),
    )


def _everything(data: Telemetry) -> Kept:
    report = baseline.keep_everything(data.stored, data.readers)
    return Kept(frozenset(report.keep), data.needed, data.later)


def _what_is_read(data: Telemetry) -> Kept:
    report = optimized.unread_series(data.stored, data.readers)
    return Kept(frozenset(report.keep), data.needed, data.later)


def readers_are_served(expected: Kept, result: Kept) -> bool:
    """Every series that a known reader needs must be there, with all parts of its family."""
    return expected.needed == result.needed and result.needed <= expected.names & result.names


def _cost(kept: Kept) -> Mapping[str, float]:
    return {
        "names_kept": len(kept.names),
        "later_questions_lost": sum(name not in kept.names for name in kept.later),
    }


SUITE = Suite(
    technique="measurement.unread_series",
    variants=(
        Variant("store everything", _everything),
        Variant("store what is read", _what_is_read),
    ),
    datasets={
        "small": lambda: telemetry(150, 20),
        "medium": lambda: telemetry(1_500, 100),
        "large": lambda: telemetry(9_000, 600),
    },
    equivalent=readers_are_served,
    observe=_cost,
    time_is_secondary=True,
    notes="later_questions_lost: of 100 questions nobody had thought of, those without data; "
    "the gain is storage only",
)
