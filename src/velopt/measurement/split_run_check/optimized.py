"""Run a long suite in parts, and prove afterwards that the parts were the whole.

A file that matches no part is never run, and every part is green. So the whole list is collected
once, each item is given to exactly one part, each part says what it really ran, and a check
compares the two. Everything is plain data: it does not matter which runner runs the items.
"""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SplitPart:
    """One part. ``items`` keep the order of the collected list; ``seconds`` is the expectation."""

    number: int
    name: str
    items: tuple[str, ...]
    seconds: float


@dataclass(frozen=True)
class SplitPlan:
    collected: tuple[str, ...]
    parts: tuple[SplitPart, ...]


@dataclass(frozen=True)
class PartReport:
    """What one part says it did. ``skipped``: reached and left out on purpose. ``finished``:
    the runner came to its end, whether or not tests failed.
    """

    part: int
    ran: tuple[str, ...]
    skipped: tuple[str, ...] = ()
    finished: bool = True


@dataclass(frozen=True)
class SplitCheck:
    """``problems``: one line for each thing that makes the run incomplete or unclear.

    ``not_run``: collected and reported by no part. ``twice``: reported more than once.
    ``appeared`` and ``vanished``: the list changed between collecting and running.
    """

    problems: tuple[str, ...]
    not_run: tuple[str, ...]
    twice: tuple[str, ...]
    appeared: tuple[str, ...]
    vanished: tuple[str, ...]
    ran: int
    skipped: int

    @property
    def complete(self) -> bool:
        """Every collected item was run or skipped by one part. Not: every test passed."""
        return not self.problems


def plan_split(
    items: Sequence[str],
    *,
    parts: int,
    durations: Mapping[str, float] | None = None,
    rules: Sequence[tuple[str, Callable[[str], bool]]] = (),
) -> SplitPlan:
    """Give every item of ``items`` to exactly one part.

    Each rule is a name and a predicate; the items it matches, first rule first, form a part of
    that name. All that no rule matches goes to ``parts`` further parts (fewer if there are fewer
    items), the longest first, each to the part with the least time. ``durations`` are seconds
    from earlier runs; an item without one counts as the median of those that have one. They
    change the balance, never what is run. The same arguments give the same plan.

    ``ValueError`` for an empty list, a repeated item, an impossible duration, a repeated rule
    name, or a rule that matches nothing: a runner given an empty list may run everything.
    """
    collected = tuple(items)
    if not collected or parts < 1:
        raise ValueError("there must be items, and parts from 1")
    repeated = [item for item, count in Counter(collected).items() if count > 1]
    if repeated:
        raise ValueError(f"collected twice: {', '.join(repeated[:5])}")
    known = {item: durations[item] for item in collected if durations and item in durations}
    if any(not math.isfinite(value) or value < 0 for value in known.values()):
        raise ValueError("durations must be finite and not negative")
    usual = statistics.median(known.values()) if known else 1.0
    seconds = {item: known.get(item, usual) for item in collected}

    names = [name for name, _ in rules]
    if len(set(names)) != len(names):
        raise ValueError("rules must have different names")
    matched: list[list[str]] = [[] for _ in rules]
    rest = []
    for item in collected:
        for index, (_, matches) in enumerate(rules):
            if matches(item):
                matched[index].append(item)
                break
        else:
            rest.append(item)
    groups = list(zip(names, matched, strict=True))
    for name, group in groups:
        if not group:
            raise ValueError(f"the rule {name!r} matches nothing")

    bins: list[list[str]] = [[] for _ in range(min(parts, len(rest)))]
    loads = [0.0] * len(bins)
    for item in sorted(rest, key=lambda item: (-seconds[item], item)):
        least = min(range(len(bins)), key=lambda number: (loads[number], len(bins[number])))
        bins[least].append(item)
        loads[least] += seconds[item]
    position = {item: number for number, item in enumerate(collected)}
    groups += [
        (f"rest-{number}", sorted(group, key=position.__getitem__))
        for number, group in enumerate(bins, 1)
    ]
    return SplitPlan(
        collected,
        tuple(
            SplitPart(number, name, tuple(group), math.fsum(seconds[item] for item in group))
            for number, (name, group) in enumerate(groups, 1)
        ),
    )


def check_split(
    plan: SplitPlan,
    reports: Iterable[PartReport],
    *,
    collected_after: Sequence[str] | None = None,
    allow_all_skipped: bool = False,
) -> SplitCheck:
    """Compare what the parts did with what was collected. Fails closed: a part without a report
    is a problem, and so is a part that skipped all of its items, unless ``allow_all_skipped``.

    ``collected_after``: the list collected again after the run, to name what came and went.
    """
    problems: list[str] = []
    planned = {item: part for part in plan.parts for item in part.items}
    seen: Counter[str] = Counter()
    reported: set[int] = set()
    ran = skipped = 0
    strays: list[str] = []
    numbers = {part.number: part for part in plan.parts}
    for report in reports:
        part = numbers.get(report.part)
        if part is None:
            problems.append(f"a report of part {report.part}, which is not in the plan")
            label = f"part {report.part}"
        else:
            label = f"part {part.number} ({part.name})"
            if report.part in reported:
                problems.append(f"{label} reported twice")
        reported.add(report.part)
        done = [*report.ran, *report.skipped]
        seen.update(done)
        ran += len(report.ran)
        skipped += len(report.skipped)
        if not report.finished:
            problems.append(f"{label} ended before its end")
        if not done:
            problems.append(f"{label} ran nothing")
        elif not report.ran and not allow_all_skipped:
            problems.append(f"{label} skipped all of its {len(done)} items")
        for item in done:
            planned_for = planned.get(item)
            if planned_for is not None and planned_for.number != report.part:
                strays.append(f"{item} ran in {label}, planned for part {planned_for.number}")
    problems += [
        f"part {part.number} ({part.name}): no report"
        for part in plan.parts
        if part.number not in reported
    ]
    collected = set(plan.collected)
    after = None if collected_after is None else set(collected_after)
    vanished = () if after is None else tuple(i for i in plan.collected if i not in after)
    appeared = tuple(sorted((set(seen) | (after or set())) - collected))
    not_run = tuple(item for item in plan.collected if item not in seen)
    twice = tuple(sorted(item for item, count in seen.items() if count > 1))
    problems += [f"not run: {item}" for item in not_run]
    problems += [f"run twice: {item}" for item in twice]
    problems += [f"appeared after collecting: {item}" for item in appeared]
    problems += [f"vanished after collecting: {item}" for item in vanished]
    problems += strays
    return SplitCheck(tuple(problems), not_run, twice, appeared, vanished, ran, skipped)


@dataclass(frozen=True)
class PartResources:
    folder: Path
    ports: range


def part_resources(
    number: int, root: Path, *, base_port: int = 20_000, ports: int = 100
) -> PartResources:
    """A folder and a range of ports that belong to part ``number`` alone. Creates nothing."""
    first = base_port + (number - 1) * ports
    if number < 1 or ports < 1 or base_port < 1 or first + ports > 65_536:
        raise ValueError("number and ports from 1, and the range must end below 65536")
    return PartResources(Path(root) / f"part-{number}", range(first, first + ports))


def pytest_file(node_id: str) -> str:
    """The file of a node id, for a rule: ``tests/a/test_x.py::test_y[1]`` gives the path."""
    return node_id.split("::", 1)[0]


def pytest_collected(output: str) -> list[str]:
    """The node ids in the output of ``pytest --collect-only -q``.

    ``ValueError`` if there was an error while collecting, or the number of ids differs from the
    number that pytest states: a list that lacks a file would prove nothing.
    """
    lines = _COLOUR.sub("", output).strip().splitlines()
    ids: list[str] = []
    for line in lines:
        if "::" not in line or line.startswith(("ERROR", "FAILED")):
            break
        ids.append(line)
    summary = lines[-1] if lines else ""
    stated = re.search(r"(\d+)(?:/\d+)? tests? collected", summary)
    if stated is None or re.search(r"\berrors?\b", summary) or int(stated[1]) != len(ids):
        raise ValueError(f"not a complete collection: {len(ids)} ids, then {summary!r}")
    return ids


_COLOUR = re.compile(r"\x1b\[[0-9;]*m")  # pytest colours its output for some build servers
_OUTCOME = re.compile(
    r"^(?P<id>\S.*?::.*?) (?P<outcome>PASSED|FAILED|SKIPPED|XFAIL|XPASS|ERROR)"
    r"(?: \(.*\))?(?:\s+\[\s*\d+%\])?\s*$"
)


def pytest_report(part: int, output: str, exit_code: int) -> PartReport:
    """The report of a part from the output of ``pytest -v`` and its exit code.

    Exit codes 0 and 1 mean that pytest came to its end. An id that is not found, for example
    because output of a test broke its line, is missing from the report, and the check says so.
    """
    outcomes: dict[str, str] = {}
    for line in _COLOUR.sub("", output).splitlines():
        found = _OUTCOME.match(line)
        if found:
            outcomes.setdefault(found["id"], found["outcome"])
    return PartReport(
        part,
        tuple(item for item, outcome in outcomes.items() if outcome != "SKIPPED"),
        tuple(item for item, outcome in outcomes.items() if outcome == "SKIPPED"),
        exit_code in (0, 1),
    )
