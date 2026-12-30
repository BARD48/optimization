"""One file sent over a line that breaks three times before it holds."""

from __future__ import annotations

import hashlib
import io
import random
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.io.resumable_upload.baseline import upload_whole
from velopt.io.resumable_upload.optimized import UploadSession, resume_upload

#: After what share of the file's size the line breaks: the first time, the second...
BREAKS = (0.9, 0.5, 0.7)
PART = 1 << 18
Folder = tempfile.TemporaryDirectory[str]


@dataclass(frozen=True)
class Outcome:
    digest: str
    sent: int


class Line:
    """Carries parts to a session, and breaks in the middle of one when its time has come."""

    def __init__(self, session: UploadSession, size: int) -> None:
        self.session, self.sent = session, 0
        self._left = [int(size * share) for share in BREAKS]

    def offset(self) -> int:
        return self.session.offset()

    def append(self, offset: int, data: bytes) -> int:
        return self.session.append(offset, self._carry(data))

    def _carry(self, data: bytes) -> Iterator[bytes]:
        for at in range(0, len(data), 1 << 16):
            piece = data[at : at + (1 << 16)]
            if self._left:
                if len(piece) > self._left[0]:
                    self._left.pop(0)
                    raise ConnectionResetError
                self._left[0] -= len(piece)
            self.sent += len(piece)
            yield piece


def _whole(source: io.BytesIO, size: int, line: Line) -> None:
    def start() -> Line:
        line.session.abort()
        line.session = _session(line.session._part.parent, size)
        return line

    upload_whole(source, size, start, part_bytes=PART)


def _resumed(source: io.BytesIO, size: int, line: Line) -> None:
    resume_upload(source, size, line, part_bytes=PART, pause=lambda failures: None)


def _session(folder: Path, size: int) -> UploadSession:
    return UploadSession(folder, "upload", size=size)


def _with(
    send: Callable[[io.BytesIO, int, Line], None],
) -> Callable[[tuple[Folder, bytes]], Outcome]:
    def run(prepared: tuple[Folder, bytes]) -> Outcome:
        folder, data = Path(prepared[0].name), prepared[1]
        line = Line(_session(folder, len(data)), len(data))
        send(io.BytesIO(data), len(data), line)
        with open(line.session.finish(folder / "done"), "rb") as file:
            return Outcome(hashlib.file_digest(file, "sha256").hexdigest(), line.sent)

    return run


def _start(data: bytes) -> tuple[Folder, bytes]:
    return Folder(), data


def _stop(prepared: tuple[Folder, bytes]) -> None:
    prepared[0].cleanup()


SUITE = Suite(
    technique="io.resumable_upload",
    variants=(
        Variant("start over", _with(_whole), setup=_start, teardown=_stop),
        Variant("resume", _with(_resumed), setup=_start, teardown=_stop),
    ),
    datasets={
        "small": lambda: random.Random(1).randbytes(1 << 20),
        "medium": lambda: random.Random(2).randbytes(1 << 23),
        "large": lambda: random.Random(3).randbytes(1 << 26),
    },
    equivalent=lambda expected, result: expected.digest == result.digest,
    observe=lambda result: {"bytes_sent": result.sent},
    time_is_secondary=True,
    notes="the line is a function in this process; on a real one the bytes sent are the time",
)
