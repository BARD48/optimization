"""Render PDF pages one after another while somebody consumes them.

Rendering a whole document up front keeps every page in memory, tens of megabytes each. Here one
thread owns the document and renders ahead, but only into free places of a small window. The
consumer takes the pages in order, and asking for the next page gives the place of the last back.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable, Generator
from pathlib import Path

import pypdfium2 as pdfium

#: PDFium must not be entered by two threads at once. All calls in this module take this lock.
PDFIUM_LOCK = threading.Lock()


class PageImage:
    """One rendered page: ``height`` rows of ``stride`` bytes, RGB, top row first."""

    __slots__ = ("_pixels", "height", "index", "stride", "width")

    def __init__(self, index: int, width: int, height: int, stride: int, pixels: memoryview):
        self.index = index
        self.width = width
        self.height = height
        self.stride = stride
        self._pixels: memoryview | None = pixels

    @property
    def pixels(self) -> memoryview:
        """The pixels, without a copy. Raises ``ValueError`` once the page was given back."""
        if self._pixels is None:
            raise ValueError(f"page {self.index} was given back; copy pixels you want to keep")
        return self._pixels

    def release(self) -> None:
        """Let go of the pixels. Calling it again does nothing."""
        self._pixels = None


def render_page(page: pdfium.PdfPage, index: int, scale: float) -> PageImage:
    """Render one open page to RGB. The bitmap's shell is closed, its pixels stay valid."""
    bitmap = page.render(scale=scale, rev_byteorder=True)
    try:
        pixels = memoryview(bitmap.buffer).cast("B")
        return PageImage(index, bitmap.width, bitmap.height, bitmap.stride, pixels)
    finally:
        bitmap.close()


def iter_pages(
    source: bytes | str | Path,
    *,
    scale: float = 1.0,
    window: int = 2,
    render: Callable[[pdfium.PdfPage, int, float], PageImage] = render_page,
    lock: threading.Lock = PDFIUM_LOCK,
) -> Generator[PageImage, None, None]:
    """Yield the pages of a PDF in order, never holding more than ``window`` rendered images.

    **A page is yours until you ask for the next one.** Then its pixels are released; copy them if
    you need them longer. The window counts the page you hold, so ``window=1`` renders each page
    only when it is asked for, and ``window=2`` renders the next one while you work on this one.
    ``scale=1`` is 72 pixels per inch.

    Nothing is opened before the first page is asked for. An error of the PDF library is raised in
    its place, after the pages before it. The document and its pages are closed when the iteration
    ends in any way; to end it early, call ``close()`` on the result or use ``contextlib.closing``.
    That waits for the page being rendered.

    PDFium allows one thread at a time in the whole process. If other code uses it meanwhile, let
    that code take ``PDFIUM_LOCK`` as well, or pass your own ``lock``. One iterator is for one
    consumer thread.
    """
    if window < 1 or not scale > 0:
        raise ValueError("window must be at least 1 and scale above 0")
    return _consume(source, scale, window, render, lock)


def _consume(
    source: bytes | str | Path,
    scale: float,
    window: int,
    render: Callable[[pdfium.PdfPage, int, float], PageImage],
    lock: threading.Lock,
) -> Generator[PageImage, None, None]:
    places = threading.Semaphore(window)
    ready: queue.SimpleQueue[PageImage | BaseException | None] = queue.SimpleQueue()
    stop = threading.Event()

    def work() -> None:
        try:
            _render_all(source, scale, render, lock, places, stop, ready)
        except BaseException as error:
            ready.put(error)
        else:
            ready.put(None)

    thread = threading.Thread(target=work, name="page-window", daemon=True)
    thread.start()
    try:
        while True:
            item = ready.get()
            if item is None:
                return
            if isinstance(item, BaseException):
                raise item
            yield item
            item.release()
            places.release()
    finally:
        stop.set()
        places.release()
        thread.join()


def _render_all(
    source: bytes | str | Path,
    scale: float,
    render: Callable[[pdfium.PdfPage, int, float], PageImage],
    lock: threading.Lock,
    places: threading.Semaphore,
    stop: threading.Event,
    ready: queue.SimpleQueue[PageImage | BaseException | None],
) -> None:
    """Runs in the rendering thread, the only one that touches the document."""
    with lock:
        document = pdfium.PdfDocument(source)
    try:
        with lock:
            count = len(document)
        for index in range(count):
            places.acquire()
            if stop.is_set():
                return
            with lock:
                page = document[index]
                try:
                    ready.put(render(page, index, scale))
                finally:
                    page.close()
    finally:
        with lock:
            document.close()
