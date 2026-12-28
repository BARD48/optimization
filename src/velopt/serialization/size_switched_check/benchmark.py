"""Files of JSON lines below and above the switch."""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.serialization.size_switched_check.baseline import check_whole
from velopt.serialization.size_switched_check.optimized import LinesVerdict, check_lines


class Upload:
    """A file that is removed after the runs of a variant."""

    def __init__(self, data: bytes) -> None:
        self._folder = tempfile.TemporaryDirectory()
        self.path = Path(self._folder.name) / "upload.jsonl"
        self.path.write_bytes(data)

    def remove(self) -> None:
        self._folder.cleanup()


def _whole(upload: Upload) -> LinesVerdict:
    return check_whole(upload.path)


def _stream(upload: Upload) -> LinesVerdict:
    return check_lines(upload.path, whole_below=0)


def _switched(upload: Upload) -> LinesVerdict:
    return check_lines(upload.path)


def _variant(name: str, run: Callable[[Upload], Any]) -> Variant:
    return Variant(name, run, setup=Upload, teardown=Upload.remove)


def _lines(count: int, times: int = 1) -> Callable[[], bytes]:
    return lambda: b"".join(json.dumps(row).encode() + b"\n" for row in records(count)) * times


SUITE = Suite(
    technique="serialization.size_switched_check",
    variants=(
        _variant("whole", _whole),
        _variant("stream", _stream),
        _variant("switched", _switched),
    ),
    datasets={"small": _lines(200), "medium": _lines(3_000), "large": _lines(5_000, times=8)},
    notes="small and medium are below the switch of 1 MiB, large is above it",
)
