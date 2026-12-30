"""A browser with a cache visits a small site several times; one file changes in between."""

from __future__ import annotations

import hashlib
import re
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from http.client import HTTPConnection
from pathlib import Path
from posixpath import dirname, join, normpath

from velopt.bench import Suite, Variant
from velopt.bench.servers import LocalServer, Reply, Request
from velopt.io.immutable_assets import baseline, optimized

Publish = Callable[[Path, Path], object]
Headers = Callable[[str], Mapping[str, str]]
_REFERENCE = re.compile(rb'(?:href="|src="|url\()([^")]+)')


@dataclass(frozen=True)
class Site:
    """``before`` and ``after`` hold the files of two releases; visits are spread over both."""

    before: Mapping[str, bytes]
    after: Mapping[str, bytes]
    visits: int


@dataclass(frozen=True)
class Outcome:
    rendered: list[bytes]
    requests: int
    sent: int


def make_site(parts: int, size: int, visits: int) -> Site:
    """One page with ``parts`` style sheets, each with a picture of its own, and as many scripts."""
    files = {
        "index.html": "".join(
            f'<link rel="stylesheet" href="css/{n}.css"><script src="js/{n}.js"></script>\n'
            for n in range(parts)
        ).encode()
    }
    for n in range(parts):
        files[f"css/{n}.css"] = b"/* %b */ i { background: url(../img/%d.png) }" % (b"~" * size, n)
        files[f"js/{n}.js"] = b"console.log(%d) // %b" % (n, b"~" * size)
        files[f"img/{n}.png"] = b"picture %d " % n * (size // 10)
    return Site(files, {**files, "img/0.png": b"another picture"}, visits)


class _Browser:
    """Keeps answers as ``Cache-Control`` allows, and asks with ``If-None-Match`` otherwise."""

    def __init__(self, port: int) -> None:
        self._connection = HTTPConnection("127.0.0.1", port, timeout=10)
        self._cache: dict[str, tuple[bytes, str, str]] = {}

    def get(self, path: str) -> bytes:
        body, tag, control = self._cache.get(path, (b"", "", ""))
        if "immutable" in control:
            return body
        self._connection.request("GET", "/" + path, headers={"If-None-Match": tag} if tag else {})
        answer = self._connection.getresponse()
        fresh = answer.read()
        if answer.status == 304:
            return body
        if answer.status != 200:
            raise RuntimeError(f"{path}: status {answer.status}")
        self._cache[path] = (fresh, answer.headers["ETag"], answer.headers["Cache-Control"])
        return fresh

    def render(self, path: str) -> bytes:
        """The file with everything it refers to put in its place: what a reader would see."""
        content, folder = self.get(path), dirname(path)
        if not path.endswith((".html", ".css")):
            return content
        return _REFERENCE.sub(
            lambda match: self.render(normpath(join(folder, match[1].decode()))), content
        )

    def close(self) -> None:
        self._connection.close()


def _release(files: Mapping[str, bytes], publish: Publish) -> dict[str, tuple[bytes, str]]:
    """Publish the files in a temporary folder. Returns content and tag of each published path."""
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder, "source"), Path(folder, "target")
        for name, content in files.items():
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            (source / name).write_bytes(content)
        publish(source, target)
        found = {p: p.read_bytes() for p in target.rglob("*") if p.is_file()}
    return {
        "/" + path.relative_to(target).as_posix(): (body, f'"{hashlib.sha256(body).hexdigest()}"')
        for path, body in found.items()
    }


class _Host:
    """Both releases, published by one of the variants, and a server that shows one of them."""

    def __init__(self, site: Site, publish: Publish, headers: Headers) -> None:
        self.site, self._headers = site, headers
        self.releases = [_release(files, publish) for files in (site.before, site.after)]
        self.current = self.releases[0]
        self.server = LocalServer(self._answer).__enter__()

    def _answer(self, request: Request) -> Reply:
        content, tag = self.current[request.path]
        headers = {**self._headers(request.path), "ETag": tag}
        if request.headers.get("If-None-Match") == tag:
            return Reply(status=304, headers=headers)
        return Reply(content, headers=headers)

    def close(self) -> None:
        self.server.__exit__(None, None, None)


def _visit(host: _Host) -> Outcome:
    host.server.reset()
    browser = _Browser(host.server.port)
    rendered = []
    try:
        for visit in range(host.site.visits):
            host.current = host.releases[visit * 2 >= host.site.visits]
            rendered.append(browser.render("index.html"))
    finally:
        browser.close()
    return Outcome(rendered, host.server.requests, host.server.sent)


def _variant(name: str, publish: Publish, headers: Headers) -> Variant:
    return Variant(
        name, _visit, setup=lambda site: _Host(site, publish, headers), teardown=_Host.close
    )


SUITE = Suite(
    technique="io.immutable_assets",
    variants=(
        _variant("ask about every file", baseline.publish_tree, baseline.cache_headers),
        _variant("digest in the name", optimized.fingerprint_tree, optimized.cache_headers),
    ),
    datasets={
        "small": lambda: make_site(2, 2000, 4),
        "medium": lambda: make_site(6, 20_000, 6),
        "large": lambda: make_site(15, 20_000, 10),
    },
    equivalent=lambda expected, result: expected.rendered == result.rendered,
    observe=lambda result: {"requests": result.requests, "sent_by_server": result.sent},
    time_is_secondary=True,
    notes="a local server answers at once; over a network each request also costs a round trip",
)
