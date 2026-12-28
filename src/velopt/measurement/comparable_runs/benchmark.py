"""File names against manifests, for pairs of runs of which many differ in something hidden."""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from velopt.bench import Suite, Variant
from velopt.measurement.comparable_runs import baseline, optimized
from velopt.measurement.comparable_runs.optimized import RunManifest

MACHINE: dict[str, optimized.Value] = {
    "system": "Linux",
    "architecture": "x86_64",
    "processors": 8,
}


@dataclass(frozen=True)
class Run:
    file: str
    manifest: str


@dataclass(frozen=True)
class Pair:
    first: Run
    second: Run
    same: bool


@dataclass(frozen=True)
class Verdicts:
    accepted: tuple[bool, ...]
    truth: tuple[bool, ...]


def _pairs(count: int) -> list[Pair]:
    pick, pairs = random.Random(count), []
    for number in range(count):
        base = RunManifest(
            data=optimized.digest_data([f"rows {number}".encode()]),
            settings={"workers": 4, "batch": pick.choice((10, 100)), "cache": True},
            versions={"python": "3.12.4", "library": "2.1"},
            machine=MACHINE,
        )
        change = pick.choice(("none", "none", "data", "setting", "version", "machine"))
        other = {
            "none": base,
            "data": replace(base, data=optimized.digest_data([b"other rows"])),
            "setting": replace(base, settings={**base.settings, "cache": False}),
            "version": replace(base, versions={**base.versions, "library": "2.2"}),
            "machine": replace(base, machine={**MACHINE, "processors": 16}),
        }[change]
        first = Run(f"search-{number}-2024-05-01.json", base.to_json())
        second = Run(f"search-{number}-2024-05-08.json", other.to_json())
        pairs.append(Pair(first, second, change == "none"))
    return pairs


def _by_name(pairs: Sequence[Pair]) -> Verdicts:
    accepted = tuple(baseline.same_series(pair.first.file, pair.second.file) for pair in pairs)
    return Verdicts(accepted, tuple(pair.same for pair in pairs))


def _by_manifest(pairs: Sequence[Pair]) -> Verdicts:
    accepted = tuple(
        optimized.compare_manifests(pair.first.manifest, pair.second.manifest).comparable
        for pair in pairs
    )
    return Verdicts(accepted, tuple(pair.same for pair in pairs))


def both_accept_equal_runs(expected: Verdicts, result: Verdicts) -> bool:
    return expected.truth == result.truth and all(
        first and second
        for first, second, same in zip(
            expected.accepted, result.accepted, expected.truth, strict=True
        )
        if same
    )


def _facts(verdicts: Verdicts) -> Mapping[str, float]:
    pairs = zip(verdicts.accepted, verdicts.truth, strict=True)
    return {
        "wrongly_compared": sum(accepted and not same for accepted, same in pairs),
        "different_pairs": sum(not same for same in verdicts.truth),
    }


SUITE = Suite(
    technique="measurement.comparable_runs",
    variants=(Variant("file names", _by_name), Variant("manifests", _by_manifest)),
    datasets={
        "small": lambda: _pairs(100),
        "medium": lambda: _pairs(1_000),
        "large": lambda: _pairs(10_000),
    },
    equivalent=both_accept_equal_runs,
    observe=_facts,
    time_is_secondary=True,
    notes="wrongly_compared: pairs with other data, settings, versions or machines that were "
    "taken for comparable",
)
