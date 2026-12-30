"""Two tests of the same function: both pass, and one of them misses the border."""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.measurement.mutation_check import baseline, optimized

SUBJECT, CHECKS = "mutation_subject", "mutation_checks"
FUNCTION = '''
def discount_{n}(price, count):
    """Ten per cent off from ten pieces on."""
    if count >= 10:
        return price * 9 // 10
    return price
'''
WEAK = "    assert (f_{n}(100, 1), f_{n}(100, 50)) == (100, 90)\n"
STRONG = "    assert (f_{n}(100, 9), f_{n}(100, 10)) == (100, 90)\n"


def write_modules(folder: Path, functions: int) -> None:
    """A module with functions to test, and one with a weak and a thorough check of them."""
    numbers = range(functions)
    names = ", ".join(f"discount_{n} as f_{n}" for n in numbers)
    (folder / f"{SUBJECT}.py").write_text("".join(FUNCTION.format(n=n) for n in numbers))
    (folder / f"{CHECKS}.py").write_text(
        f"from {SUBJECT} import {names}\n\n\n"
        "def weak():\n" + "".join(WEAK.format(n=n) for n in numbers) + "\n\n"
        "def thorough():\n" + "".join(STRONG.format(n=n) for n in numbers)
    )


@dataclass(frozen=True)
class Judged:
    """Whether each check passes, and how many faults it let through, if that is known."""

    passes: Mapping[str, bool]
    missed: Mapping[str, int]


def _folder(functions: int) -> Path:
    folder = Path(tempfile.mkdtemp(prefix="mutation-check-"))
    write_modules(folder, functions)
    return folder


def _importable_folder(functions: int) -> Path:
    folder = _folder(functions)
    sys.path.insert(0, str(folder))
    return folder


def _remove(folder: Path) -> None:
    if str(folder) in sys.path:
        sys.path.remove(str(folder))
        for name in (SUBJECT, CHECKS):
            sys.modules.pop(name, None)
    for file in sorted(folder.rglob("*"), reverse=True):
        if file.is_dir():
            file.rmdir()
        else:
            file.unlink()
    folder.rmdir()


def _trust(folder: Path) -> Judged:
    return Judged({name: baseline.passes(f"{CHECKS}:{name}") for name in ("weak", "thorough")}, {})


def _with_mutants(folder: Path) -> Judged:
    missed = {}
    for name in ("weak", "thorough"):
        report = optimized.survivors(SUBJECT, f"{CHECKS}:{name}", path=[folder], workers=4)
        missed[name] = len(report.survived)
    return Judged(dict.fromkeys(missed, True), missed)


def _facts(judged: Judged) -> Mapping[str, float]:
    return {
        "weak_check_misses": judged.missed.get("weak", 0),
        "thorough_check_misses": judged.missed.get("thorough", 0),
    }


SUITE = Suite(
    technique="measurement.mutation_check",
    variants=(
        Variant("the test passes", _trust, setup=_importable_folder, teardown=_remove),
        Variant("planted faults", _with_mutants, setup=_folder, teardown=_remove),
    ),
    datasets={"small": lambda: 1, "medium": lambda: 2, "large": lambda: 3},
    equivalent=lambda expected, result: expected.passes == result.passes,
    observe=_facts,
    time_is_secondary=True,
    notes="misses: planted faults that a passing check did not notice; there are six for each "
    "function, and each one starts a process",
)
