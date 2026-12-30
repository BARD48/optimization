"""Made-up groups near their limit: which of them are really short of memory?"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.reclaimable_memory.baseline import memory_in_use, nearly_full
from velopt.measurement.reclaimable_memory.optimized import split_group_memory

LIMIT = 1 << 30


@dataclass(frozen=True)
class Group:
    stat: str
    current: str
    short: bool  #: its memory that cannot be dropped fills the limit


@dataclass(frozen=True)
class Alarms:
    totals: tuple[int, ...]
    false: int
    missed: int


def make_groups(count: int, seed: int = 1) -> list[Group]:
    pick, groups = random.Random(seed), []
    for number in range(count):
        short = number % 3 == 0
        needed = int(LIMIT * (pick.uniform(0.92, 0.99) if short else pick.uniform(0.2, 0.7)))
        cache = int(LIMIT * pick.uniform(0.95, 0.999)) - needed
        cache = max(cache, 0)
        shared, kernel = needed // 10, needed // 20
        parts = {
            "anon": needed - shared - kernel,
            "file": cache + shared,
            "kernel": kernel,
            "kernel_stack": kernel // 4,
            "pagetables": kernel // 4,
            "sock": 0,
            "shmem": shared,
            "file_mapped": cache // 5,
            "file_dirty": 0,
            "file_writeback": 0,
            "inactive_file": cache // 2,
            "active_file": cache - cache // 2,
            "slab_reclaimable": 0,
            "pgfault": pick.randrange(10**9),
        }
        stat = "".join(f"{name} {value}\n" for name, value in parts.items())
        groups.append(Group(stat, f"{needed + cache}\n", short))
    return groups


def _all(judge: Callable[[Group], tuple[int, bool]]) -> Callable[[list[Group]], Alarms]:
    def run(groups: list[Group]) -> Alarms:
        said = [(group, *judge(group)) for group in groups]
        return Alarms(
            tuple(total for _, total, _ in said),
            sum(alarm and not group.short for group, _, alarm in said),
            sum(group.short and not alarm for group, _, alarm in said),
        )

    return run


def _one_figure(group: Group) -> tuple[int, bool]:
    return memory_in_use(group.current), nearly_full(group.current, LIMIT)


def _split(group: Group) -> tuple[int, bool]:
    memory = split_group_memory(group.stat, group.current)
    return memory.total or 0, (memory.needed or 0) > 0.9 * LIMIT


def _facts(alarms: Alarms) -> Mapping[str, float]:
    return {"false_alarms": alarms.false, "missed": alarms.missed}


SUITE = Suite(
    technique="measurement.reclaimable_memory",
    variants=(Variant("one figure", _all(_one_figure)), Variant("split", _all(_split))),
    datasets={
        "small": lambda: make_groups(600),
        "medium": lambda: make_groups(6_000),
        "large": lambda: make_groups(24_000),
    },
    equivalent=lambda a, b: a.totals == b.totals,
    observe=_facts,
    time_is_secondary=True,
    notes="a third of the groups are short of memory; all of them show a figure near the limit",
)
