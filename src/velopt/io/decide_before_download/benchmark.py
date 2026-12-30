"""A list of links to files of several types and sizes, of which only small PDF files are wanted.

Names, types and sizes are partly missing in the list, and some files are not what they say.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.servers import LocalServer, Reply, Request, ask
from velopt.io.decide_before_download.baseline import select_after
from velopt.io.decide_before_download.optimized import Candidate, Selector

LIMIT = 100_000


@dataclass(frozen=True)
class File:
    path: str
    type: str
    body: bytes
    listed_type: bool
    listed_size: bool


@dataclass(frozen=True)
class Outcome:
    accepted: list[tuple[str, int]]
    sent: int
    requests: int


def _files(count: int) -> list[File]:
    pick = random.Random(count)
    files = []
    for number in range(count):
        kind = pick.choice(["pdf", "pdf", "large pdf", "page", "image", "nameless pdf", "liar"])
        size = pick.randint(5_000, 60_000)
        if kind in ("large pdf", "image"):
            size *= 10
        start = b"%PDF-1.7\n" if "pdf" in kind else b"<html>\n"
        suffix = {"page": "html", "image": "png", "nameless pdf": "php?id=1"}.get(kind, "pdf")
        media = {"page": "text/html", "image": "image/png"}.get(kind, "application/pdf")
        body = start + pick.randbytes(size)
        listed = pick.random() < 0.5, pick.random() < 0.5
        files.append(File(f"/{number}.{suffix}", media, body, *listed))
    return files


def _start(files: list[File]) -> tuple[LocalServer, list[File]]:
    by_path = {file.path: file for file in files}

    def answer(request: Request) -> Reply:
        file = by_path[request.path]
        return Reply(file.body, headers={"Content-Type": file.type})

    return LocalServer(answer).__enter__(), files


def _stop(prepared: tuple[LocalServer, list[File]]) -> None:
    prepared[0].__exit__(None, None, None)


def _get(url: str) -> tuple[str | None, bytes]:
    answer = ask(url)
    return answer.headers.get("Content-Type"), answer.body


def _head(url: str) -> tuple[str | None, int | None]:
    headers = ask(url, "HEAD").headers
    return headers.get("Content-Type"), int(headers.get("Content-Length") or 0) or None


Select = Callable[[Selector, list[Candidate]], Iterator[tuple[Candidate, bytes]]]


def _with(select: Select) -> Callable[[tuple[LocalServer, list[File]]], Outcome]:
    def run(prepared: tuple[LocalServer, list[File]]) -> Outcome:
        server, files = prepared
        server.reset()
        candidates = [
            Candidate(
                server.url(file.path),
                type=file.type if file.listed_type else None,
                size=len(file.body) if file.listed_size else None,
            )
            for file in files
        ]
        selector = Selector(
            ["application/pdf"], max_bytes=LIMIT, check=lambda body: body.startswith(b"%PDF-")
        )
        accepted = [
            (candidate.url.removeprefix(server.url()), hash(body))
            for candidate, body in select(selector, candidates)
        ]
        return Outcome(accepted, server.sent, server.requests)

    return run


SUITE = Suite(
    technique="io.decide_before_download",
    variants=(
        Variant(
            "fetch, then filter",
            _with(lambda selector, found: select_after(selector, found, _get)),
            setup=_start,
            teardown=_stop,
        ),
        Variant(
            "decide, then fetch",
            _with(lambda selector, found: selector.select(found, _get, _head)),
            setup=_start,
            teardown=_stop,
        ),
    ),
    datasets={
        "small": lambda: _files(10),
        "medium": lambda: _files(60),
        "large": lambda: _files(120),
    },
    equivalent=lambda expected, result: expected.accepted == result.accepted,
    observe=lambda result: {"sent_by_server": result.sent, "requests": result.requests},
    notes="a local server; over a real network the bytes weigh more than here, and so does each"
    " extra request",
)
