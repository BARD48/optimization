"""Generated modules with planted waits: which of them does a check find?"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.no_foreign_wait.baseline import grep_waits
from velopt.measurement.no_foreign_wait.optimized import find_waits_in_transactions

HEAD = "import asyncio\nimport httpx\nfrom asyncio import sleep as pause\n\n"
OPEN = "async def step{n}(conn, client, pool, lock, job):\n    async with conn.transaction():\n"
HARMLESS = (
    "        row = await conn.fetchrow('SELECT 1')\n",
    "        async for row in conn.cursor('SELECT 1'):\n            print(row)\n",
    "        await asyncio.wait_for(conn.execute('SELECT 1'), 5)\n",
)
PLAIN = ("        await asyncio.sleep(1)\n", "        await httpx.get('x')\n")
HIDDEN = (
    "        await client.post('x')\n",
    "        await pause(1)\n",
    "        await asyncio.gather(job)\n",
    "        async with lock:\n            print()\n",
    "        async with pool.acquire() as other:\n            print(other)\n",
)
INNOCENT = (
    "        print('see httpx.get')\n",
    "        async def later():\n            await asyncio.sleep(1)\n",
)


@dataclass(frozen=True)
class Module:
    source: str
    plain: frozenset[int]
    hidden: frozenset[int]


@dataclass(frozen=True)
class Outcome:
    plain: tuple[frozenset[int], ...]
    missed: int
    false_alarms: int


def make_module(functions: int, seed: int) -> Module:
    pick = random.Random(seed)
    text, plain, hidden = HEAD, set(), set()
    for number in range(functions):
        text += OPEN.format(n=number)
        for kind in pick.choices((HARMLESS, PLAIN, HIDDEN, INNOCENT), (6, 1, 1, 1), k=6):
            line = text.count("\n") + 1
            text += pick.choice(kind)
            if kind is PLAIN:
                plain.add(line)
            elif kind is HIDDEN:
                hidden.add(line)
        text += "    await asyncio.sleep(0)\n\n"
    return Module(text, frozenset(plain), frozenset(hidden))


def _all(find: Callable[[str], list[int]]) -> Callable[[list[Module]], Outcome]:
    def run(modules: list[Module]) -> Outcome:
        found = [(module, set(find(module.source))) for module in modules]
        return Outcome(
            tuple(frozenset(lines & module.plain) for module, lines in found),
            sum(len(module.hidden - lines) for module, lines in found),
            sum(len(lines - module.plain - module.hidden) for module, lines in found),
        )

    return run


def _tree(source: str) -> list[int]:
    return [wait.line for wait in find_waits_in_transactions(source)]


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {"missed": outcome.missed, "false_alarms": outcome.false_alarms}


SUITE = Suite(
    technique="measurement.no_foreign_wait",
    variants=(Variant("text search", _all(grep_waits)), Variant("syntax tree", _all(_tree))),
    datasets={
        "small": lambda: [make_module(20, seed) for seed in range(4)],
        "medium": lambda: [make_module(50, seed) for seed in range(20)],
        "large": lambda: [make_module(50, seed) for seed in range(50)],
    },
    equivalent=lambda a, b: a.plain == b.plain,
    observe=_facts,
    time_is_secondary=True,
    notes="both must find every plain sleep and web request inside of a transaction",
)
