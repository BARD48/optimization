"""The usual way: pass the stream on as it comes. After a failure its beginning is gone."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from velopt.io.replayable_body.optimized import BodyNotReplayable


class OneShotBody:
    """Streams the source once. A second attempt needs a new source from the caller."""

    replayable = False

    def __init__(self, source: Iterable[bytes]) -> None:
        self._source: Iterable[bytes] | None = source

    def __iter__(self) -> Iterator[bytes]:
        source, self._source = self._source, None
        if source is None:
            raise BodyNotReplayable("this body was streamed")
        return iter(source)
