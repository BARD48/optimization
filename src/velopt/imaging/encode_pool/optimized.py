"""A small encoder pool that never holds more than a fixed number of raw images.

A raw page is many times larger than its encoded file. If one thread renders and encodes in turn,
the renderer waits for every encoding. If it hands the images to a pool without a limit, rendering
runs ahead and raw images pile up. Here a slot is taken *before* the next image is produced, so
the producer is only asked for an image when there is room for it.
"""

from __future__ import annotations

import threading
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor, wait
from types import TracebackType
from typing import Generic, TypeVar

Raw = TypeVar("Raw")
Encoded = TypeVar("Encoded")


class BoundedEncoder(Generic[Raw, Encoded]):
    """Runs ``encode`` on ``workers`` threads, for at most ``limit`` images at a time.

    ``encode`` must be safe to call from several threads. The pool pays off when it releases the
    interpreter lock, as zlib and imaging libraries do for their main work. ``limit`` defaults to
    ``workers + 1``: one image can be produced while all workers are busy.
    """

    def __init__(
        self, encode: Callable[[Raw], Encoded], *, workers: int = 2, limit: int | None = None
    ) -> None:
        limit = workers + 1 if limit is None else limit
        if workers < 1 or limit < 1:
            raise ValueError("workers and limit must be at least 1")
        self._encode = encode
        self._limit = limit
        self._pool = ThreadPoolExecutor(workers, thread_name_prefix="encoder")
        self._lock = threading.Lock()
        self._images = 0
        self._closed = False
        #: The largest number of raw images that existed at once: in production, queued or encoding.
        self.peak_images = 0

    def encode_all(self, images: Iterable[Raw]) -> Iterator[Encoded]:
        """Yield the encoded images in the order of ``images``.

        ``images`` is advanced in the caller's thread only, and only while fewer than ``limit``
        images are between production and hand-over; it should not keep its own references. An error
        in ``encode`` or in ``images`` is raised in its place in the order, after the results before
        it. Ending the iterator early (``close()``, an error, a ``break`` that drops it) cancels
        what is queued and waits for the encodings under way, so nothing of it runs on.

        Several threads may each run their own call on one encoder; the limit holds per call.
        """
        if self._closed:
            raise RuntimeError("the encoder is closed")
        return self._run(iter(images))

    def _run(self, source: Iterator[Raw]) -> Iterator[Encoded]:
        waiting: deque[tuple[Future[Encoded], list[Raw]]] = deque()
        failure: Exception | None = None
        more = True
        try:
            while True:
                while more and len(waiting) < self._limit:
                    self._count(1)
                    try:
                        box = [next(source)]
                        waiting.append((self._pool.submit(self._work, box), box))
                    except BaseException as error:
                        self._count(-1)
                        more = False
                        if not isinstance(error, Exception):
                            raise
                        failure = None if isinstance(error, StopIteration) else error
                if not waiting:
                    break
                try:
                    result = waiting[0][0].result()
                except CancelledError:
                    raise RuntimeError("the encoder was closed") from None
                waiting.popleft()
                yield result
            if failure is not None:
                raise failure
        finally:
            failure = None  # it refers to this frame through its traceback
            self._drop(waiting)

    def _drop(self, waiting: deque[tuple[Future[Encoded], list[Raw]]]) -> None:
        """Cancel what has not begun, wait for the rest, and let go of every image."""
        running = []
        while waiting:
            future, box = waiting.popleft()
            if future.cancel():
                box.clear()  # the pool still holds the cancelled call for a while
                self._count(-1)
            else:
                running.append(future)
        wait(running)

    def _work(self, box: list[Raw]) -> Encoded:
        # The box hands the only reference over, so the image is gone when encode returns.
        try:
            return self._encode(box.pop())
        finally:
            self._count(-1)

    def _count(self, change: int) -> None:
        with self._lock:
            self._images += change
            self.peak_images = max(self.peak_images, self._images)

    def close(self) -> None:
        """Cancel what is queued, wait for the encodings under way and end the threads."""
        self._closed = True
        self._pool.shutdown(wait=True, cancel_futures=True)

    def __enter__(self) -> BoundedEncoder[Raw, Encoded]:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()
