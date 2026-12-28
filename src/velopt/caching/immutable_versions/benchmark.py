"""Workflows with shared blocks, stored compactly and expanded for each request."""

from __future__ import annotations

import json
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.caching.immutable_versions import VersionedCache
from velopt.caching.immutable_versions.baseline import ExpandedEachTime


@dataclass(frozen=True)
class Request:
    name: str
    version: int
    content: str
    published: bool


@dataclass(frozen=True)
class Outcome:
    facts: list[tuple[int, str]]
    expanded: int


def expand(content: str | bytes) -> dict[str, Any]:
    """Parse, and put the shared blocks in the place of the references to them."""
    stored = json.loads(content)
    blocks = {block["name"]: block for block in stored["blocks"]}
    return {
        "title": stored["title"],
        "steps": [{**blocks[step["use"]], "position": step["at"]} for step in stored["steps"]],
    }


def requests(steps: int, count: int, seed: int = 1) -> list[Request]:
    """Ten published versions, asked for again and again, and a draft now and then."""
    pick = random.Random(seed)
    contents = []
    for number in range(11):
        blocks = [{**row, "name": f"block-{at}"} for at, row in enumerate(records(20, number))]
        used = [{"use": f"block-{pick.randrange(20)}", "at": at} for at in range(steps)]
        contents.append(json.dumps({"title": f"flow {number}", "blocks": blocks, "steps": used}))
    return [
        Request("flow", number, contents[number], published=number < 10)
        for number in (pick.randrange(11) for _ in range(count))
    ]


def _with(make: Callable[[Callable[..., Any]], Any]) -> Callable[[list[Request]], Outcome]:
    def run(asked: list[Request]) -> Outcome:
        expanded = 0

        def counted(content: str | bytes) -> dict[str, Any]:
            nonlocal expanded
            expanded += 1
            return expand(content)

        cache, facts = make(counted), []
        for one in asked:
            flow = cache.get(one.name, one.version, one.content, published=one.published)
            facts.append((sum(step["id"] for step in flow["steps"]), flow["steps"][-1]["note"]))
        return Outcome(facts, expanded)

    return run


SUITE = Suite(
    technique="caching.immutable_versions",
    variants=(
        Variant("expand each time", _with(ExpandedEachTime)),
        Variant("published once", _with(VersionedCache)),
    ),
    datasets={
        "small": lambda: requests(50, 100),
        "medium": lambda: requests(200, 500),
        "large": lambda: requests(300, 1_000),
    },
    equivalent=lambda expected, result: expected.facts == result.facts,
    observe=lambda r: {"expanded": r.expanded},
    notes="one request in eleven is for a draft, which no variant keeps",
)
