"""A repeated run over documents: everything again, or only what a manifest shows as changed."""

from __future__ import annotations

import shutil
import tempfile
import zlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.skip_unchanged import baseline
from velopt.indexing.skip_unchanged.optimized import Manifest, RunReport

Inputs = dict[str, bytes]
Data = tuple[Inputs, Inputs]


@dataclass
class Store:
    """The output of the processing: a compressed text and its commonest words."""

    items: dict[str, tuple[bytes, list[tuple[str, int]]]] = field(default_factory=dict)
    processed: int = 0

    def process(self, key: str, content: bytes) -> None:
        self.processed += 1
        commonest = Counter(content.decode().casefold().split()).most_common(5)
        self.items[key] = (zlib.compress(content, 9), commonest)

    def discard(self, key: str) -> None:
        self.items.pop(key, None)

    def update(self, manifest: Manifest, inputs: Inputs) -> RunReport:
        return manifest.run(inputs, self.process, self.discard, self.items.clear)


@dataclass
class LastRun:
    """What the previous run left behind: its output and its manifest file."""

    folder: Path
    manifest: bytes
    items: dict[str, tuple[bytes, list[tuple[str, int]]]]
    inputs: Inputs


def _data(count: int) -> Data:
    """The documents of the last run, and today's: one gone, one new, one in fifty changed."""
    pool = words((count + 1) * 400, seed=count)
    texts = [" ".join(pool[at * 400 : at * 400 + 400]).encode() for at in range(count + 1)]
    before = {f"doc-{n}": texts[n] for n in range(count)}
    now = {
        key: content + b" More." if n % 50 == 1 else content
        for n, (key, content) in enumerate(before.items())
        if n
    }
    now["doc-new"] = texts[count]
    return before, now


def _after_last_run(pick: Callable[[Data], Inputs]) -> Callable[[Data], LastRun]:
    def setup(data: Data) -> LastRun:
        folder = Path(tempfile.mkdtemp(prefix="velopt-"))
        store = Store()
        path = folder / "manifest"
        inputs = pick(data)
        store.update(Manifest(path, "1"), inputs)
        return LastRun(folder, path.read_bytes(), store.items, data[1])

    return setup


def _everything(data: Data) -> Store:
    store = Store()
    baseline.run_all(data[1], store.process, store.items.clear)
    return store


def _with_manifest(last: LastRun) -> Store:
    path = last.folder / "manifest"
    path.write_bytes(last.manifest)  # every sample starts from the same last run
    store = Store(dict(last.items))
    store.update(Manifest(path, "1"), last.inputs)
    return store


def _clean(last: LastRun) -> None:
    shutil.rmtree(last.folder)


SUITE = Suite(
    technique="indexing.skip_unchanged",
    variants=(
        Variant("process everything", _everything),
        Variant("manifest, a few changed", _with_manifest, _after_last_run(lambda d: d[0]), _clean),
        Variant(
            "manifest, nothing changed", _with_manifest, _after_last_run(lambda d: d[1]), _clean
        ),
    ),
    datasets={
        "small": lambda: _data(50),
        "medium": lambda: _data(300),
        "large": lambda: _data(1_000),
    },
    equivalent=lambda expected, result: expected.items == result.items,
    observe=lambda store: {"processed": store.processed},
    notes="the outputs are compared; the manifest variants include reading and saving the file",
)
