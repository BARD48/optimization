"""An import timed in a running program against one in a fresh interpreter."""

from __future__ import annotations

import contextlib
import importlib
from collections.abc import Callable, Mapping

from velopt.bench import Suite, Variant
from velopt.measurement.import_cost import baseline, optimized

Costs = list[optimized.ImportCost]


def _already_running(names: list[str]) -> list[str]:
    """A program that has been running for a while has all of its modules loaded."""
    for name in names:
        with contextlib.suppress(ImportError):
            importlib.import_module(name)
    return names


def _each(cost: Callable[[str], optimized.ImportCost]) -> Callable[[list[str]], Costs]:
    return lambda names: [cost(name) for name in names]


def same_success(expected: Costs, result: Costs) -> bool:
    """Both must agree about which modules can be imported at all."""
    return [(cost.module, cost.error is None) for cost in expected] == [
        (cost.module, cost.error is None) for cost in result
    ]


def _facts(costs: Costs) -> Mapping[str, float]:
    return {"modules_counted": sum(cost.modules or 0 for cost in costs)}


SUITE = Suite(
    technique="measurement.import_cost",
    variants=(
        Variant("in the running program", _each(baseline.import_cost)),
        Variant("fresh interpreter", _each(lambda name: optimized.import_cost(name, runs=1))),
    ),
    datasets={
        "small": lambda: _already_running(["csv"]),
        "medium": lambda: _already_running(["csv", "no_such_module"]),
        "large": lambda: _already_running(["csv", "no_such_module", "asyncio", "unittest"]),
    },
    equivalent=same_success,
    observe=_facts,
    time_is_secondary=True,
    notes="modules_counted: modules that the imports load, as each way sees it; starting an "
    "interpreter takes its time",
)
