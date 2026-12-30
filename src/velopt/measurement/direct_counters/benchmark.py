"""A made-up folder of counter files, asked object by object and read in one pass."""

from __future__ import annotations

import random
import shutil
import tempfile
import weakref
from collections.abc import Callable
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.measurement.direct_counters.baseline import by_query
from velopt.measurement.direct_counters.optimized import CounterFiles, CounterSample

WANTED = ("cpu.stat", "memory.current")


class CounterFolder:
    """Folders with counter files in a temporary place, deleted together with this object."""

    def __init__(self, objects: int, seed: int = 1) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="velopt-counters-"))
        self.remove = weakref.finalize(self, shutil.rmtree, self.root, ignore_errors=True)
        pick = random.Random(seed)
        for number in range(objects):
            folder = self.root / f"group-{number:04}"
            folder.mkdir()
            busy, system = pick.randrange(10**9), pick.randrange(10**8)
            contents = {
                "cpu.stat": f"usage_usec {busy + system}\nuser_usec {busy}\nsystem_usec {system}\n",
                "memory.current": f"{pick.randrange(10**10)}\n",
                "memory.stat": "".join(f"kind_{k} {pick.randrange(10**8)}\n" for k in range(40)),
                "pids.current": f"{pick.randrange(1, 200)}\n",
            }
            if pick.random() < 0.05:
                contents["memory.current"] = "1234"  # half-written
            for name, text in contents.items():
                (folder / name).write_text(text, encoding="utf-8", newline="\n")


def _direct(data: CounterFolder) -> CounterSample:
    return CounterFiles(data.root, WANTED).sample()


def same_counters(expected: CounterSample, result: CounterSample) -> bool:
    return (expected.objects, expected.unknown) == (result.objects, result.unknown)


def _folder(objects: int) -> Callable[[], CounterFolder]:
    return lambda: CounterFolder(objects)


SUITE = Suite(
    technique="measurement.direct_counters",
    variants=(
        Variant("a question for each object", lambda data: by_query(data.root, WANTED)),
        Variant("files in one pass", _direct),
    ),
    datasets={"small": _folder(10), "medium": _folder(80), "large": _folder(400)},
    equivalent=same_counters,
    observe=lambda sample: {"files_read": sample.files},
    notes="the question is answered inside of the process; a child process for each costs more",
)
