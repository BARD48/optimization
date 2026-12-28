"""A configuration file that each request reads, replaced once in the middle."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.caching.file_identity import cached_by_file
from velopt.caching.file_identity.baseline import parsed_each_time

READS = 20


@dataclass(frozen=True)
class Outcome:
    seen: list[tuple[int, str]]
    parsed: int


def _put(folder: Path, number: int, rows: list[dict[str, Any]]) -> None:
    """Write beside the file, then rename, as a careful writer does."""
    beside = folder / f"config-{number}.tmp"
    beside.write_text(json.dumps({"revision": number, "rows": rows}), encoding="utf-8")
    os.replace(beside, folder / "config.json")


def _with(
    wrap: Callable[[Callable[[str], Any]], Callable[[str], Any]],
) -> Callable[[tuple[Path, list[dict[str, Any]]]], Outcome]:
    def run(given: tuple[Path, list[dict[str, Any]]]) -> Outcome:
        folder, rows = given
        parsed = 0

        def parse(path: str) -> Any:
            nonlocal parsed
            parsed += 1
            with open(path, encoding="utf-8") as file:
                return json.load(file)

        load, path, seen = wrap(parse), str(folder / "config.json"), []
        _put(folder, 1, rows)
        for number in range(READS):
            if number == READS // 2:
                _put(folder, 2, rows[1:])
            config = load(path)
            seen.append((config["revision"], config["rows"][0]["name"]))
        return Outcome(seen, parsed)

    return run


def _folder(rows: list[dict[str, Any]]) -> tuple[Path, list[dict[str, Any]]]:
    return Path(tempfile.mkdtemp(prefix="velopt-")), rows


def _remove(given: tuple[Path, list[dict[str, Any]]]) -> None:
    shutil.rmtree(given[0], ignore_errors=True)


SUITE = Suite(
    technique="caching.file_identity",
    variants=(
        Variant("parse each time", _with(parsed_each_time), setup=_folder, teardown=_remove),
        Variant("parse when changed", _with(cached_by_file), setup=_folder, teardown=_remove),
    ),
    datasets={
        "small": lambda: records(100),
        "medium": lambda: records(1_000),
        "large": lambda: records(4_000),
    },
    equivalent=lambda expected, result: expected.seen == result.seen,
    observe=lambda r: {"parsed": r.parsed},
    notes=f"{READS} reads; both variants also write the file twice, which is part of the time",
)
