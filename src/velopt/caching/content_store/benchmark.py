"""The second run of a job whose documents have not changed."""

from __future__ import annotations

import random
import shutil
import tempfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.caching.content_store import ContentStore
from velopt.caching.content_store.baseline import PlainFiles, Recompute

SETTINGS = {"level": 9, "rounds": 6}


@dataclass
class Job:
    documents: list[bytes]
    folder: Path | None = None
    computed: list[int] = field(default_factory=lambda: [0])


@dataclass(frozen=True)
class Outcome:
    results: list[bytes]
    computed: int


def _work(document: bytes) -> bytes:
    """Stands for something slow: compress repeatedly with different parts left out."""
    best = document
    for skip in range(SETTINGS["rounds"]):
        best = min(best, zlib.compress(document[skip:], SETTINGS["level"]), key=len)
    return best


def _run(store: Any, documents: list[bytes]) -> Outcome:
    computed = 0

    def compute(document: bytes) -> bytes:
        nonlocal computed
        computed += 1
        return _work(document)

    results = [
        store.get_or_compute(document, SETTINGS, lambda document=document: compute(document))
        for document in documents
    ]
    return Outcome(results, computed)


def _folder(job: Job) -> Path:
    assert job.folder is not None  # the first run has made it
    return job.folder


def _variant(name: str, make: Callable[[Path], Any]) -> Variant:
    def first_run(documents: list[bytes]) -> Job:
        job = Job(documents, Path(tempfile.mkdtemp(prefix="velopt-")))
        _run(make(_folder(job)), documents)
        return job

    def second_run(job: Job) -> Outcome:
        return _run(make(_folder(job)), job.documents)

    def clean(job: Job) -> None:
        shutil.rmtree(_folder(job), ignore_errors=True)

    return Variant(name, second_run, setup=first_run, teardown=clean)


def documents(count: int, words: int, seed: int = 1) -> list[bytes]:
    base = text(words, seed).encode()
    pick = random.Random(seed)
    return [b"%d " % number + base[pick.randrange(500) :] for number in range(count)]


SUITE = Suite(
    technique="caching.content_store",
    variants=(
        _variant("start over", lambda folder: Recompute()),
        _variant("plain files", PlainFiles),
        _variant(
            "content store",
            lambda folder: ContentStore(folder, "bench", version="1", max_bytes=50_000_000),
        ),
    ),
    datasets={
        "small": lambda: documents(10, 1_000),
        "medium": lambda: documents(20, 2_000),
        "large": lambda: documents(40, 2_500),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda r: {"computed": r.computed},
    notes="the timed part is the second run; the first one, which fills the stores, is not timed",
)
