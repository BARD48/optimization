"""A long series of failed outputs: what is on the disk afterwards, and can the latest be read?"""

from __future__ import annotations

import random
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.bounded_quarantine.baseline import KeepAll
from velopt.reliability.bounded_quarantine.optimized import Quarantine

LATEST = 3


@dataclass(frozen=True)
class Outcome:
    latest: list[bytes]
    files: int
    size: int


def _fail(outputs: list[bytes], make: Callable[[Path], KeepAll | Quarantine]) -> Outcome:
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root) / "failed"
        place = make(folder)
        for number, content in enumerate(outputs):
            output = Path(root) / f"output-{number}"
            output.write_bytes(content)
            place.keep(output)
        sizes = [file.stat().st_size for file in folder.iterdir()]
        latest = [file.read_bytes() for file in place.kept()[-LATEST:]]
    return Outcome(latest, len(sizes), sum(sizes))


def _all(outputs: list[bytes]) -> Outcome:
    return _fail(outputs, KeepAll)


def _bounded(outputs: list[bytes]) -> Outcome:
    now = [time.time()]

    def clock() -> float:
        now[0] += 60  # a minute passes between any two looks at the clock
        return now[0]

    return _fail(
        outputs,
        lambda folder: Quarantine(folder, max_files=8, max_bytes=100_000, clock=clock),
    )


def _outputs(count: int) -> Callable[[], list[bytes]]:
    def make() -> list[bytes]:
        pick = random.Random(count)
        return [pick.randbytes(pick.randint(1_000, 20_000)) for _ in range(count)]

    return make


SUITE = Suite(
    technique="reliability.bounded_quarantine",
    variants=(Variant("keep all", _all), Variant("bounded", _bounded)),
    datasets={"small": _outputs(12), "medium": _outputs(60), "large": _outputs(250)},
    equivalent=lambda expected, result: expected.latest == result.latest,
    observe=lambda outcome: {"files_left": outcome.files, "bytes_left": outcome.size},
    time_is_secondary=True,
    notes=f"both must still hold the latest {LATEST} outputs, byte for byte",
)
