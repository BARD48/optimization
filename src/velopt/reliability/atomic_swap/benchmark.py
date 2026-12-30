"""Build a folder of files, rebuild it, and then let a rebuild fail halfway."""

from __future__ import annotations

import contextlib
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.atomic_swap import build_and_swap
from velopt.reliability.atomic_swap.baseline import build_in_place

Files = dict[str, bytes]
Builder = Callable[[Path], None]


@dataclass(frozen=True)
class Outcome:
    after_success: Files
    after_failure: Files


def _builder(version: int, files: int, fails_at: int | None = None) -> Builder:
    def build(folder: Path) -> None:
        folder.mkdir()
        for number in range(files):
            if number == fails_at:
                raise OSError("the source is gone")
            (folder / f"part-{number}").write_bytes(b"%d" % version * 2000)

    return build


def _read(folder: Path) -> Files:
    return {path.name: path.read_bytes() for path in sorted(folder.iterdir())}


def _run(replace: Callable[[Path, Builder], None]) -> Callable[[int], Outcome]:
    def run(files: int) -> Outcome:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "index"
            replace(target, _builder(1, files))
            replace(target, _builder(2, files))
            after_success = _read(target)
            with contextlib.suppress(OSError):
                replace(target, _builder(3, files, fails_at=files // 2))
            return Outcome(after_success, _read(target))

    return run


SUITE = Suite(
    technique="reliability.atomic_swap",
    variants=(
        Variant("rebuild in place", _run(build_in_place)),
        Variant("build and swap", _run(build_and_swap)),
    ),
    datasets={"small": lambda: 4, "medium": lambda: 15, "large": lambda: 50},
    equivalent=lambda expected, result: expected.after_success == result.after_success,
    observe=lambda outcome: {
        "files": len(outcome.after_success),
        "good_files_after_a_failed_rebuild": sum(
            outcome.after_failure.get(name) == content
            for name, content in outcome.after_success.items()
        ),
    },
    time_is_secondary=True,
    notes="the swap also flushes every file to the disk before it renames, and that takes time",
)
