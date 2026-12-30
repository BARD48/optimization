"""The usual way: build the complete record, then see whether anybody wants it."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from velopt.measurement.free_when_off.optimized import SpanRecord


class EagerTracer:
    """Reads the clock and builds a record for every span, exported or not."""

    def __init__(self, export: Callable[[SpanRecord], None] | None = None) -> None:
        self.export = export
        self.built = 0

    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[dict[str, Any]]:
        start, error = time.perf_counter(), None
        try:
            yield attributes
        except BaseException as raised:
            error = type(raised).__name__
            raise
        finally:
            seconds = time.perf_counter() - start
            record = SpanRecord(name, start, seconds, dict(attributes), error)
            self.built += 1
            if self.export is not None:
                self.export(record)
