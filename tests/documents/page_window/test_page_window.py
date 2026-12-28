import threading
import weakref
from contextlib import closing
from itertools import accumulate, islice

import pytest

pdfium = pytest.importorskip("pypdfium2")

from velopt.bench.pdfs import KINDS, Page, make_pdf  # noqa: E402
from velopt.documents.page_window import baseline, iter_pages, render_page  # noqa: E402

WAIT = 10


@pytest.fixture(scope="module")
def document():
    return make_pdf(
        [Page(KINDS[n % 4], width=200, height=260 + n, pixels=(60, 80)) for n in range(9)]
    )


@pytest.fixture
def opened(monkeypatch):
    """Every document and page handle that PDFium hands out must be closed again."""
    handles = []
    for name, change in (
        ("FPDF_LoadMemDocument64", 1),
        ("FPDF_CloseDocument", -1),
        ("FPDF_LoadPage", 1),
        ("FPDF_ClosePage", -1),
    ):
        original = getattr(pdfium.raw, name)

        def spy(*arguments, original=original, change=change, name=name):
            result = original(*arguments)
            if change < 0 or result:
                handles.append((name, change))
            return result

        monkeypatch.setattr(pdfium.raw, name, spy)
    return handles


@pytest.fixture(autouse=True)
def no_thread_is_left():
    yield
    assert not [t for t in threading.enumerate() if t.name == "page-window"]


def balance(handles):
    return sum(change for _, change in handles)


def facts(image):
    return image.index, image.width, image.height, image.stride, bytes(image.pixels)


@pytest.mark.parametrize("window", [1, 2, 3, 9, 50])
@pytest.mark.parametrize("scale", [0.5, 1.7])
def test_every_window_gives_the_pages_of_the_baseline_in_order(document, window, scale):
    expected = [facts(image) for image in baseline.render_all(document, scale=scale)]
    assert [facts(image) for image in iter_pages(document, scale=scale, window=window)] == expected
    assert len(expected) == 9


@pytest.mark.parametrize("window", [1, 2, 4])
def test_no_more_images_than_the_window_are_ever_alive(document, window):
    lives = []

    def render(*arguments):
        image = render_page(*arguments)
        lives.append(1)
        weakref.finalize(image.pixels.obj, lives.append, -1)
        return image

    kept = list(iter_pages(document, window=window, render=render))
    assert max(accumulate(lives)) <= window
    assert sum(lives) == 0  # although the page objects themselves were kept
    assert len(kept) == 9


@pytest.mark.parametrize("window", [1, 2, 3])
def test_the_thread_runs_ahead_by_the_window_and_no_further(document, window):
    rendered, enough = [], threading.Event()

    def render(page, index, scale):
        rendered.append(index)
        if len(rendered) == window:
            enough.set()
        return render_page(page, index, scale)

    pages = iter_pages(document, window=window, render=render)
    assert rendered == []  # nothing happens before the first page is asked for
    assert next(pages).index == 0
    assert enough.wait(WAIT)
    threading.Event().wait(0.03)  # time in which a thread without a limit would go on
    assert rendered == list(range(window))
    pages.close()
    assert rendered == list(range(window))


def test_a_page_ends_when_the_next_one_is_asked_for(document):
    with closing(iter_pages(document, window=2)) as pages:
        first = next(pages)
        copy = bytes(first.pixels)
        next(pages)
        with pytest.raises(ValueError, match="page 0 was given back"):
            first.pixels  # noqa: B018
        assert len(copy) == first.stride * first.height


@pytest.mark.parametrize("taken", range(10))
def test_ending_early_closes_page_and_document(document, opened, taken):
    pages = iter_pages(document, window=3)
    assert len(list(islice(pages, taken))) == min(taken, 9)
    pages.close()
    assert balance(opened) == 0
    if taken:
        assert opened[0][0] == "FPDF_LoadMemDocument64"
        assert opened[-1][0] == "FPDF_CloseDocument"
    else:
        assert opened == []


def test_an_abandoned_iterator_cleans_up_after_itself(document, opened):
    pages = iter_pages(document, window=2)
    next(pages)
    del pages
    assert balance(opened) == 0


def test_an_error_comes_after_the_pages_before_it(document, opened):
    def render(page, index, scale):
        if index == 3:
            raise RuntimeError("page 3 is damaged")
        return render_page(page, index, scale)

    seen = []
    with pytest.raises(RuntimeError, match="page 3"):
        for page in iter_pages(document, window=5, render=render):
            seen.append(page.index)
    assert seen == [0, 1, 2] and balance(opened) == 0


def test_an_error_of_the_consumer_closes_everything(document, opened):
    with pytest.raises(KeyError), closing(iter_pages(document)) as pages:
        for page in pages:
            raise KeyError(page.index)
    assert balance(opened) == 0


def test_a_file_that_is_no_pdf_is_reported_with_the_first_page(tmp_path):
    with pytest.raises(pdfium.PdfiumError):
        next(iter_pages(b"no pdf"))
    with pytest.raises(FileNotFoundError):
        next(iter_pages(tmp_path / "missing.pdf"))


def test_a_path_works_and_the_file_is_free_afterwards(document, tmp_path):
    path = tmp_path / "document.pdf"
    path.write_bytes(document)
    assert len([page.index for page in iter_pages(path, scale=0.3)]) == 9
    path.unlink()


def test_two_iterators_at_once_do_not_enter_the_library_together(document):
    inside, together = [], []

    def render(page, index, scale):
        inside.append(1)
        together.append(len(inside))
        image = render_page(page, index, scale)
        inside.pop()
        return image

    first = iter_pages(document, window=2, render=render, scale=0.4)
    second = iter_pages(document, window=2, render=render, scale=0.4)
    for one, other in zip(first, second, strict=True):
        assert facts(one) == facts(other)
    assert set(together) == {1}


@pytest.mark.parametrize("options", [{"window": 0}, {"scale": 0}, {"scale": float("nan")}])
def test_wrong_numbers_are_refused_at_once(document, options):
    with pytest.raises(ValueError, match="at least 1"):
        iter_pages(document, **options)
