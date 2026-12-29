"""Hash, scan and read a few members of an uploaded archive."""

from __future__ import annotations

import hashlib
import io
import random
import re
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from typing import IO

from velopt.bench import Suite, Variant
from velopt.memory.mapped_spool import baseline, optimized

SPOOL = 1 << 20
_MARKER = re.compile(rb"\x00\x01")
_MEMBER = 1 << 16


@dataclass(frozen=True)
class Upload:
    file: tempfile.SpooledTemporaryFile[bytes]
    needs_bytes: bool


@dataclass(frozen=True)
class Spec:
    members: int
    needs_bytes: bool = False


@dataclass(frozen=True)
class Found:
    digest: str
    markers: int
    members: tuple[str, ...]


def _upload(spec: Spec) -> Upload:
    draw = random.Random(spec.members)
    file = tempfile.SpooledTemporaryFile(max_size=SPOOL)  # noqa: SIM115 - teardown closes it
    with zipfile.ZipFile(file, "w") as archive:
        for number in range(spec.members):
            # A ZipInfo has a fixed date, so that the same spec always gives the same bytes.
            archive.writestr(zipfile.ZipInfo(f"part-{number}"), draw.randbytes(_MEMBER))
    return Upload(file, spec.needs_bytes)


def _work(content: bytes | memoryview, archive_file: IO[bytes] | io.RawIOBase) -> Found:
    with zipfile.ZipFile(archive_file) as archive:
        names = archive.namelist()
        chosen = (names[0], names[len(names) // 2], names[-1])
        members = tuple(hashlib.sha256(archive.read(name)).hexdigest() for name in chosen)
    markers = sum(1 for _ in _MARKER.finditer(content))
    return Found(hashlib.sha256(content).hexdigest(), markers, members)


def _read(upload: Upload) -> Found:
    content = baseline.whole_body(upload.file)
    return _work(content, io.BytesIO(content))


def _mapped(upload: Upload) -> Found:
    with optimized.mapped_body(upload.file) as body:
        if upload.needs_bytes:  # a consumer that accepts nothing but bytes
            content = bytes(body.view)
            return _work(content, io.BytesIO(content))
        return _work(body.view, body.reader())


def _data(members: int, needs_bytes: bool = False) -> Callable[[], Spec]:
    return lambda: Spec(members, needs_bytes)


def _close(upload: Upload) -> None:
    upload.file.close()


SUITE = Suite(
    technique="memory.mapped_spool",
    variants=(
        Variant("read the body", _read, setup=_upload, teardown=_close),
        Variant("map the file", _mapped, setup=_upload, teardown=_close),
    ),
    datasets={
        "small": _data(1),  # stays in memory
        "medium": _data(64),
        "large": _data(384),
        "needs-bytes": _data(64, needs_bytes=True),
    },
    observe=lambda found: {"markers": found.markers},
    time_is_secondary=True,
    notes="compare the python peak; mapped pages are not Python allocations. "
    "small stays in memory and needs-bytes copies after all",
)
