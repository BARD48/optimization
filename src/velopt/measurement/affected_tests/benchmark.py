"""All tests against the selected ones, on made-up projects in layers with one hub."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.affected_tests import baseline, optimized

LAYERS = 4
HUB = "app/hub.py"


@dataclass(frozen=True)
class Project:
    sources: Mapping[str, str]
    changes: Mapping[str, str]  # kind of change -> the changed path
    needed: Mapping[str, frozenset[str]]  # known from how the project was made


def make_project(width: int) -> Project:
    """``width`` modules in each layer. A module imports the hub and two of the layer below; every
    module has one test.
    """
    draw = random.Random(width)
    sources = {"app/__init__.py": "", HUB: ""}
    uses: dict[str, set[str]] = {HUB: set()}
    for layer in range(LAYERS):
        for number in range(width):
            path = f"app/l{layer}_{number}.py"
            below = draw.sample(range(width), 2) if layer else []
            uses[path] = {HUB, *(f"app/l{layer - 1}_{n}.py" for n in below)}
            sources[path] = "from app import hub\n" + "".join(
                f"from app.l{layer - 1}_{n} import value\n" for n in below
            )
    for path in list(uses):
        test = f"tests/test_{path[4:]}"
        sources[test] = f"import app.{path[4:-3]}\n"
        reached = {path}
        waiting = [path]
        while waiting:
            for used in uses[waiting.pop()] - reached:
                reached.add(used)
                waiting.append(used)
        uses[test] = reached
    tests = [path for path in sources if path.startswith("tests/")]
    changes = {
        "top_layer": f"app/l{LAYERS - 1}_0.py",
        "middle": "app/l1_0.py",
        "bottom": "app/l0_0.py",
        "hub": HUB,
        "unknown_file": "settings.toml",
    }
    needed = {
        kind: frozenset(t for t in tests if path in uses[t] or path not in sources)
        for kind, path in changes.items()
    }
    return Project(sources, changes, needed)


@dataclass(frozen=True)
class Outcome:
    selected: Mapping[str, frozenset[str]]
    needed: Mapping[str, frozenset[str]]
    tests: int


def _all(project: Project) -> Outcome:
    tests = frozenset(baseline.all_tests(project.sources))
    return Outcome(dict.fromkeys(project.changes, tests), project.needed, len(tests))


def _selected(project: Project) -> Outcome:
    graph = optimized.build_import_graph(project.sources)
    selected = {
        kind: frozenset(optimized.affected_tests([path], graph).tests)
        for kind, path in project.changes.items()
    }
    total = sum(map(optimized.is_test_file, project.sources))
    return Outcome(selected, project.needed, total)


def misses_nothing(reference: Outcome, result: Outcome) -> bool:
    """Every needed test is selected, and nothing that does not exist."""
    return all(
        result.needed[kind] <= chosen <= reference.selected[kind]
        for kind, chosen in result.selected.items()
    )


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {
        f"share_{kind}": round(len(chosen) / outcome.tests, 2)
        for kind, chosen in outcome.selected.items()
    }


SUITE = Suite(
    technique="measurement.affected_tests",
    variants=(Variant("all tests", _all), Variant("selected by imports", _selected)),
    datasets={
        "small": lambda: make_project(10),
        "medium": lambda: make_project(50),
        "large": lambda: make_project(200),
    },
    equivalent=misses_nothing,
    observe=_facts,
    time_is_secondary=True,
    notes="share_*: selected part of the test files per kind of change; the hub does not pay. "
    "The time is that of reading the graph, not of running tests",
)
