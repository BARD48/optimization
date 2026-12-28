"""One image, built after each of many commits, with its steps in two orders."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.io.layer_order.baseline import one_copy_recipe
from velopt.io.layer_order.optimized import SimulatedBuild, SourceChange, simulate_builds

BASE, INSTALL, COMPILE = "python:3", "pip install -r requirements.txt", "python -m compileall ."
COMMAND = '["python", "main.py"]'
USUAL = one_copy_recipe(BASE, INSTALL, "REVISION", COMMAND, steps=[COMPILE])
#: The same steps in another order; only the manifest is copied twice.
LAYERED = f"""\
FROM {BASE}
WORKDIR /app
COPY requirements.txt ./
RUN {INSTALL}
COPY . .
RUN {COMPILE}
ARG REVISION
LABEL revision=$REVISION
CMD {COMMAND}
"""
RUN_BYTES = {INSTALL: 180_000_000, COMPILE: 400_000}


@dataclass(frozen=True)
class History:
    files: dict[str, int]
    commits: list[SourceChange]


def make_history(modules: int, commits: int, seed: int = 1) -> History:
    """Most commits change a few modules, one in twelve the dependencies."""
    pick = random.Random(seed)
    names = [f"app/module_{number}.py" for number in range(modules)]
    files = {name: pick.randint(500, 9_000) for name in names}
    files |= {"requirements.txt": 700, "main.py": 900}
    changes = []
    for number in range(commits):
        changed: dict[str, int | None] = {
            name: pick.randint(500, 9_000) for name in pick.sample(names, pick.randint(1, 3))
        }
        if pick.random() < 1 / 12:
            changed["requirements.txt"] = 700 + number
        changes.append(SourceChange(files=changed, args={"REVISION": f"r{number}"}))
    return History(files, changes)


def _simulate(recipe: str) -> Callable[[History], list[SimulatedBuild]]:
    return lambda history: simulate_builds(
        recipe, history.files, history.commits, run_bytes=RUN_BYTES
    )


def same_images(expected: list[SimulatedBuild], result: list[SimulatedBuild]) -> bool:
    """After every commit both images hold the same files and results of the same commands."""
    return [build.content for build in expected] == [build.content for build in result]


SUITE = Suite(
    technique="io.layer_order",
    variants=(
        Variant("one copy, then install", _simulate(USUAL)),
        Variant("dependencies first", _simulate(LAYERED)),
    ),
    datasets={
        "small": lambda: make_history(30, 20),
        "medium": lambda: make_history(100, 100),
        "large": lambda: make_history(300, 300),
    },
    equivalent=same_images,
    observe=lambda builds: {
        "rebuilt_steps": sum(len(build.rebuilt) for build in builds),
        "shipped_mb": round(sum(build.shipped_bytes for build in builds) / 1e6, 1),
    },
    time_is_secondary=True,
    notes="simulated builds; the time is that of the simulation and says nothing about a builder",
)
