"""Changes to made-up code bases, judged by a fixed number and by a ratchet."""

from __future__ import annotations

import random
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.measurement.ratchet_gate import baseline, optimized

PLAIN = ("nothing", "move", "add", "remove")
TRICKY = ("swap", "counter broken")
TODAY = date(2026, 1, 1)
Code = dict[str, str]


@dataclass(frozen=True)
class Change:
    kind: str
    before: Code
    after: Code


def code_base(files: int, seed: int) -> Code:
    """Each file has some plain lines and a few calls that are counted."""
    pick = random.Random(seed)
    code = {}
    for number in range(files):
        lines = [f"value_{number}_{n} = {n}" for n in range(20)]
        lines += [f"slow_call({number}, {n})" for n in range(pick.randrange(1, 4))]
        code[f"file_{number}.py"] = "\n".join(lines) + "\n"
    return code


def change(kind: str, code: Code) -> Code:
    after = dict(code)
    first, second = list(after)[:2]
    lines = after[first].splitlines()
    call = next(line for line in lines if line.startswith("slow_call"))
    if kind in ("move", "remove", "swap"):
        lines.remove(call)
        after[first] = "\n".join(lines) + "\n"
    if kind == "move":
        after[second] += call + "\n"
    if kind in ("add", "swap"):
        after[second] += "slow_call(new)\n"
    return {} if kind == "counter broken" else after


def _data(files: int) -> list[Change]:
    changes = []
    for seed, kind in enumerate((*PLAIN, *TRICKY)):
        code = code_base(files, seed)
        changes.append(Change(kind, code, change(kind, code)))
    return changes


def _counter(code: Code) -> Callable[[], optimized.Tally]:
    return optimized.line_counter(code.items, r"slow_call\(", sample="slow_call()")


def _number(changes: list[Change]) -> list[tuple[str, bool]]:
    results = []
    for one in changes:
        limit = len(_counter(one.before)().found)
        found = {"slow": _counter(one.after)().found}
        results.append((one.kind, baseline.within_limits(found, {"slow": limit})))
    return results


def _ratchet(changes: list[Change]) -> list[tuple[str, bool]]:
    results = []
    with tempfile.TemporaryDirectory() as folder:
        for one in changes:
            path = Path(folder) / "baseline.json"
            path.unlink(missing_ok=True)
            optimized.update_ratchet({"slow": _counter(one.before)}, path, today=TODAY)
            report = optimized.check_ratchet({"slow": _counter(one.after)}, path, today=TODAY)
            results.append((one.kind, report.passed))
    return results


def same_on_plain(expected: list[tuple[str, bool]], result: list[tuple[str, bool]]) -> bool:
    """For plain additions, removals and moves both must say the same."""
    return len(expected) == len(result) and all(
        a == b for a, b in zip(expected, result, strict=True) if a[0] in PLAIN
    )


def _facts(results: list[tuple[str, bool]]) -> Mapping[str, float]:
    right = {"nothing": True, "move": True, "remove": True}
    return {"wrong_verdicts": sum(ok != right.get(kind, False) for kind, ok in results)}


SUITE = Suite(
    technique="measurement.ratchet_gate",
    variants=(Variant("a number in a script", _number), Variant("ratchet", _ratchet)),
    datasets={
        "small": lambda: _data(5),
        "medium": lambda: _data(100),
        "large": lambda: _data(1000),
    },
    equivalent=same_on_plain,
    observe=_facts,
    time_is_secondary=True,
    notes="plain moves, additions and removals are judged alike; a swap and a dead counter are not",
)
