"""Good files and one that is far too long, fetched from a local server."""

from __future__ import annotations

import random
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.servers import LocalServer, Reply, Request
from velopt.io.bounded_download import baseline, optimized

PIECE = 1 << 16


@dataclass(frozen=True)
class Job:
    """``files`` good answers of ``size`` bytes, and one of ``excess`` bytes without a length."""

    files: int
    size: int
    excess: int


@dataclass
class Prepared:
    server: LocalServer
    folder: tempfile.TemporaryDirectory[str]
    job: Job


@dataclass(frozen=True)
class Outcome:
    results: list[str]
    sent: int


def _start(job: Job) -> Prepared:
    good = random.Random(job.size).randbytes(job.size)

    def endless() -> Iterator[bytes]:
        for _ in range(job.excess // PIECE):
            yield bytes(PIECE)

    def answer(request: Request) -> Reply:
        return Reply(good) if request.path != "/excess" else Reply(endless())

    return Prepared(LocalServer(answer).__enter__(), tempfile.TemporaryDirectory(), job)


def _stop(prepared: Prepared) -> None:
    prepared.server.__exit__(None, None, None)
    prepared.folder.cleanup()


def _with(download: Callable[..., Any]) -> Callable[[Prepared], Outcome]:
    def run(prepared: Prepared) -> Outcome:
        server, job = prepared.server, prepared.job
        server.reset()
        results = []
        for name in [*(f"/{number}" for number in range(job.files)), "/excess"]:
            target = Path(prepared.folder.name) / "target"
            try:
                results.append(download(server.url(name), target, max_bytes=job.size).sha256)
            except optimized.DownloadTooLarge:
                results.append("too large")
        return Outcome(results, server.sent)

    return run


SUITE = Suite(
    technique="io.bounded_download",
    variants=(
        Variant("read whole", _with(baseline.download), setup=_start, teardown=_stop),
        Variant("bounded", _with(optimized.download), setup=_start, teardown=_stop),
    ),
    datasets={
        "small": lambda: Job(files=2, size=1 << 16, excess=1 << 21),
        "medium": lambda: Job(files=2, size=1 << 19, excess=1 << 23),
        "large": lambda: Job(files=2, size=1 << 20, excess=1 << 24),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda result: {"sent_by_server": result.sent},
    notes="both refuse the file that is too long, one of them before it has arrived; the server's"
    " work is part of the time",
)
