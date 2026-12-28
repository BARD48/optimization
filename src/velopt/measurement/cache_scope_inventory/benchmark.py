"""Generated modules with caches of many shapes: a search by name against the reading of code."""

from __future__ import annotations

import random

from velopt.bench import Suite, Variant
from velopt.measurement.cache_scope_inventory import baseline, optimized

#: Each shape makes one container that everybody shares.
SHAPES = (
    "lookup_cache_{n} = {{}}",
    "seen_{n} = set()",
    "class Store{n}:\n    def __init__(self):\n        self.items = {{}}\nstore_{n} = Store{n}()",
    "from functools import lru_cache\n@lru_cache\ndef load_{n}(name):\n    return name",
    "def collect_{n}(item, found=[]):\n    found.append(item)\n    return found",
    "class Registry{n}:\n    handlers = []",
)


def modules(count: int, seed: int = 1) -> dict[str, str]:
    pick = random.Random(seed)
    made = {}
    for number in range(count):
        parts = [f"LIMITS_{number} = (1, 2)"]
        parts += [pick.choice(SHAPES).format(n=f"{number}_{i}") for i in range(4)]
        made[f"app.module_{number}"] = "\n\n".join(parts)
    return made


def _by_name(sources: dict[str, str]) -> list[str]:
    return baseline.grep_caches(sources)


def _by_code(sources: dict[str, str]) -> list[str]:
    return [c.key for c in optimized.find_shared_containers(sources).found]


SUITE = Suite(
    technique="measurement.cache_scope_inventory",
    variants=(Variant("search by name", _by_name), Variant("read the code", _by_code)),
    datasets={
        "small": lambda: modules(20),
        "medium": lambda: modules(150),
        "large": lambda: modules(600),
    },
    equivalent=lambda named, read: set(named) <= set(read),
    observe=lambda keys: {"shared_containers_found": len(keys)},
    time_is_secondary=True,
    notes="every generated module shares four containers",
)
