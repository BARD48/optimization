"""A tool reads a tree behind a local server that answers one request for each file or folder.

The server stands for the slow boundary. Every variant must give the tool the same content;
compare the round trips and the bytes. On one machine a round trip costs next to nothing, so the
times here say little about a real remote file system.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.bench.servers import LocalServer, Reply, Request
from velopt.io.staged_tree import baseline, optimized


@dataclass(frozen=True)
class Spec:
    folders: int
    files: int
    words: int
    #: The tool reads only the first two files.
    two_only: bool = False


@dataclass(frozen=True)
class Seen:
    digest: str
    requests: int
    sent: int


class World:
    """A project on disk and the server in front of it."""

    def __init__(self, spec: Spec) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        content = text(spec.words).encode()
        for parent in (*(f"src/part{n}" for n in range(spec.folders)), "node_modules/library"):
            (self.root / parent).mkdir(parents=True)
            for number in range(spec.files):
                (self.root / parent / f"m{number}.py").write_bytes(content + b"\n%d" % number)
        self.wanted = ("src/part0/m0.py", "src/part0/m1.py") if spec.two_only else None
        self.server = LocalServer(self._answer).__enter__()
        self.connection = http.client.HTTPConnection(self.server.host, self.server.port, timeout=30)

    def _answer(self, request: Request) -> Reply:
        kind, _, rest = request.path.lstrip("/").partition("/")
        path = self.root / unquote(rest)
        if kind == "list":
            entries = sorted((p.name, p.is_dir()) for p in path.iterdir())
            return Reply(json.dumps(entries).encode())
        if kind == "file":
            return Reply(path.read_bytes())
        return Reply(optimized.pack_tree(self.root))

    def get(self, target: str) -> Iterator[bytes]:
        self.connection.request("GET", target)
        response = self.connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{target}: status {response.status}")
        while piece := response.read(1 << 16):
            yield piece

    def listdir(self, path: str) -> Sequence[tuple[str, bool]]:
        answer = json.loads(b"".join(self.get("/list/" + quote(path))))
        return [(name, is_folder) for name, is_folder in answer]

    def read(self, path: str) -> bytes:
        return b"".join(self.get("/file/" + quote(path)))

    def close(self) -> None:
        self.connection.close()
        self.server.__exit__(None, None, None)
        self.folder.cleanup()


def _tool(files: Iterator[tuple[str, bytes]]) -> str:
    digest = hashlib.sha256()
    for path, content in sorted(files):
        digest.update(f"{path}\0{len(content)}\0".encode())
        digest.update(content)
    return digest.hexdigest()


def _by_request(world: World) -> Seen:
    world.server.reset()
    if world.wanted:
        digest = _tool((path, world.read(path)) for path in world.wanted)
    else:
        digest = _tool(baseline.read_tree(world, optimized.DEFAULT_EXCLUDE))
    return Seen(digest, world.server.requests, world.server.sent)


def _one_stream(world: World) -> Seen:
    world.server.reset()
    with optimized.unpack_tree(world.get("/tree")) as tree:
        paths = (
            [tree.root / name for name in world.wanted]
            if world.wanted
            else [path for path in tree.root.rglob("*") if path.is_file()]
        )
        digest = _tool((p.relative_to(tree.root).as_posix(), p.read_bytes()) for p in paths)
    return Seen(digest, world.server.requests, world.server.sent)


def _variant(name: str, run: object) -> Variant:
    return Variant(name, run, setup=World, teardown=World.close)  # type: ignore[arg-type]


SUITE = Suite(
    technique="io.staged_tree",
    variants=(_variant("a request per file", _by_request), _variant("one stream", _one_stream)),
    datasets={
        "small": lambda: Spec(folders=3, files=5, words=40),
        "medium": lambda: Spec(folders=10, files=20, words=80),
        "large": lambda: Spec(folders=20, files=50, words=80),
        "few-large-files": lambda: Spec(folders=1, files=2, words=200_000),
        "two-of-many": lambda: Spec(folders=10, files=20, words=80, two_only=True),
    },
    equivalent=lambda a, b: a.digest == b.digest,
    observe=lambda seen: {"round_trips": seen.requests, "bytes_sent": seen.sent},
    time_is_secondary=True,
    notes="writing and reading the copy costs local time that a local server does not repay; "
    "one stream can send more bytes (headers, padding); two-of-many sends the whole tree",
)
