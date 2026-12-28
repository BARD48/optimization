"""Isolated jobs that need a folder of many small files, which takes some work to make."""

from __future__ import annotations

import hashlib
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from experiments.reliability.template_copy.baseline import InitialiseEachTime
from experiments.reliability.template_copy.optimized import TemplateStore
from velopt.bench import Suite, Variant


@dataclass(frozen=True)
class Load:
    jobs: int
    files: int
    rounds: int  # of hashing per file: what the initialisation computes


@dataclass(frozen=True)
class Outcome:
    results: list[str]
    initialised: int


class _Tool:
    """A tool with a first run that writes many small files."""

    def __init__(self, load: Load) -> None:
        self._load = load
        self.initialised = 0

    def build(self, folder: Path) -> None:
        self.initialised += 1
        for number in range(self._load.files):
            place = folder / f"part-{number % 5}"
            place.mkdir(exist_ok=True)
            content = hashlib.pbkdf2_hmac("sha256", b"%d" % number, b"tool", self._load.rounds)
            (place / f"file-{number}").write_bytes(content * 40)

    def job(self, folder: Path, number: int) -> str:
        """Reads one file and leaves its own traces."""
        file = folder / "part-0" / "file-0"
        result = hashlib.sha256(file.read_bytes() + b"%d" % number).hexdigest()
        file.write_text(result)
        return result


def _each_time(load: Load) -> Outcome:
    tool = _Tool(load)
    source = InitialiseEachTime(tool.build)
    results = []
    for number in range(load.jobs):
        with source.copy() as folder:
            results.append(tool.job(folder, number))
    return Outcome(results, tool.initialised)


def _template(load: Load) -> Outcome:
    tool, results = _Tool(load), []
    with (
        tempfile.TemporaryDirectory() as root,
        TemplateStore(root, tool.build, version="1") as store,
    ):
        for number in range(load.jobs):
            with store.copy() as folder:
                results.append(tool.job(folder, number))
    return Outcome(results, tool.initialised)


def _load(jobs: int, files: int) -> Callable[[], Load]:
    return lambda: Load(jobs, files, rounds=200)


SUITE = Suite(
    technique="reliability.template_copy",
    variants=(Variant("initialise each time", _each_time), Variant("copy a template", _template)),
    datasets={"small": _load(3, 5), "medium": _load(5, 40), "large": _load(8, 40)},
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"initialised": outcome.initialised},
    notes="many small files: writing them again is most of the work, in both variants",
)
