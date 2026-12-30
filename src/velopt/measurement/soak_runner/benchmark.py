"""Samples kept in a list against samples on disk, for a run that ends well and one that breaks."""

from __future__ import annotations

import contextlib
import json
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.measurement.soak_runner import baseline, optimized


class Service:
    """A simulated load: each step takes one second of a made-up clock and may break."""

    def __init__(self, breaks_at: int | None) -> None:
        self.now, self.steps, self.breaks_at = 0.0, 0, breaks_at

    def step(self) -> None:
        self.now += 1.0
        self.steps += 1
        if self.steps == self.breaks_at:
            raise ConnectionError("gone")

    def sample(self) -> dict[str, float]:
        return {"steps": float(self.steps)}


@dataclass(frozen=True)
class Kept:
    good_run: tuple[tuple[float, float], ...]
    after_break: int
    taken_before_break: int


def _in_a_list(service: Service, seconds: int, path: Path) -> list[tuple[float, float]]:
    try:
        baseline.run_soak(
            seconds, service.step, service.sample, path, every=10.0, clock=lambda: service.now
        )
    except ConnectionError:
        return []
    return [(s["at"], s["values"]["steps"]) for s in json.loads(path.read_text(encoding="utf-8"))]


def _on_disk(service: Service, seconds: int, path: Path) -> list[tuple[float, float]]:
    phases = [optimized.SoakPhase("load", seconds, service.step)]
    with contextlib.suppress(ConnectionError):
        optimized.run_soak(phases, service.sample, path, every=10.0, clock=lambda: service.now)
    return [(s["at"], s["values"]["steps"]) for s in optimized.read_soak(path).samples]


def _both(
    run: Callable[[Service, int, Path], list[tuple[float, float]]],
) -> Callable[[int], Kept]:
    def go(seconds: int) -> Kept:
        with tempfile.TemporaryDirectory() as folder:
            good = run(Service(None), seconds, Path(folder) / "good")
            after = run(Service(seconds * 9 // 10), seconds, Path(folder) / "broken")
        # The first sample is taken at once, then one every ten steps; the last step breaks.
        return Kept(tuple(good), len(after), (seconds * 9 // 10 - 1) // 10 + 1)

    return go


def _facts(kept: Kept) -> Mapping[str, float]:
    return {"kept_after_break": kept.after_break, "of": kept.taken_before_break}


SUITE = Suite(
    technique="measurement.soak_runner",
    variants=(
        Variant("list, written last", _both(_in_a_list)),
        Variant("one line each", _both(_on_disk)),
    ),
    datasets={"small": lambda: 1_000, "medium": lambda: 10_000, "large": lambda: 50_000},
    equivalent=lambda a, b: a.good_run == b.good_run,
    observe=_facts,
    time_is_secondary=True,
    notes="kept_after_break: samples that can still be read when the run broke near its end",
)
