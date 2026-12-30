import pytest

pdfium = pytest.importorskip("pypdfium2")
pytest.importorskip("PIL")

from velopt.bench.pdfs import Page, make_pdf  # noqa: E402
from velopt.documents.open_once import TryAgain, baseline, render_with_retry  # noqa: E402

SCALES = (0.5, 1.0, 1.5)


@pytest.fixture(scope="module")
def data():
    return make_pdf([Page(width=100, height=60), Page("scan", width=80, height=80, pixels=(9, 9))])


@pytest.fixture
def events(monkeypatch):
    seen = []
    for name, word in (
        ("FPDF_LoadMemDocument64", "open"),
        ("FPDF_LoadPage", "load"),
        ("FPDF_RenderPageBitmap", "render"),
        ("FPDF_ClosePage", "unload"),
        ("FPDF_CloseDocument", "close"),
    ):
        original = getattr(pdfium.raw, name)

        def spy(*arguments, original=original, word=word):
            seen.append(word)
            return original(*arguments)

        monkeypatch.setattr(pdfium.raw, name, spy)
    return seen


def accept_from(width, seen=None):
    def use(image):
        if seen is not None:
            seen.append(image.size)
        if image.width < width:
            raise TryAgain(f"{image.width} is too small")
        return image.size, image.mode, image.tobytes()

    return use


@pytest.mark.parametrize("attempts", [1, 2, 3])
def test_every_attempt_uses_the_same_open_page(data, events, attempts):
    size, mode, pixels = render_with_retry(data, 0, accept_from(50 * attempts), scales=SCALES)
    assert events == ["open", "load", *["render"] * attempts, "unload", "close"]
    assert size == (50 * attempts, 30 * attempts) and mode == "RGB"
    assert len(pixels) == size[0] * size[1] * 3


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("width", [0, 60, 110])
def test_the_images_are_those_of_a_new_opening(data, index, width):
    ours, usual = [], []
    result = render_with_retry(data, index, accept_from(width, ours), scales=SCALES)
    assert result == baseline.render_with_retry(
        data, index, accept_from(width, usual), scales=SCALES
    )
    assert ours == usual


def test_after_the_last_attempt_its_error_is_raised(data, events):
    seen = []
    with pytest.raises(TryAgain, match="150 is too small"):
        render_with_retry(data, 0, accept_from(10**6, seen), scales=SCALES)
    assert len(seen) == 3
    assert events == ["open", "load", "render", "render", "render", "unload", "close"]


def test_another_error_ends_the_attempts_at_once(data, events):
    def use(image):
        raise PermissionError("not allowed")

    with pytest.raises(PermissionError):
        render_with_retry(data, 0, use, scales=SCALES)
    assert events == ["open", "load", "render", "unload", "close"]


def test_other_errors_can_be_named_as_reasons(data):
    calls = []

    def use(image):
        calls.append(image.width)
        if len(calls) < 3:
            raise TimeoutError
        return "read"

    assert render_with_retry(data, 0, use, scales=(1, 1, 1), retry_on=(TimeoutError,)) == "read"
    assert calls == [100, 100, 100]
    with pytest.raises(TryAgain):
        render_with_retry(data, 0, accept_from(10**6), scales=(1, 1), retry_on=(TimeoutError,))


def test_the_opening_can_be_counted_and_a_path_is_accepted(data, tmp_path):
    path = tmp_path / "document.pdf"
    path.write_bytes(data)
    opened = []

    def open_document(source):
        opened.append(source)
        return pdfium.PdfDocument(source)

    render_with_retry(path, 1, accept_from(100), scales=SCALES, open_document=open_document)
    assert opened == [path]
    opened.clear()
    baseline.render_with_retry(
        path, 1, accept_from(100), scales=SCALES, open_document=open_document
    )
    assert opened == [path] * 3
    path.unlink()


def test_wrong_arguments_are_refused(data, events):
    for scales in ((), (1.0, 0), (float("nan"),)):
        with pytest.raises(ValueError, match="scale"):
            render_with_retry(data, 0, accept_from(1), scales=scales)
    assert events == []
    for index in (2, -1):
        with pytest.raises(IndexError, match="no page"):
            render_with_retry(data, index, accept_from(1))
    assert events == ["open", "close"] * 2
    with pytest.raises(pdfium.PdfiumError):
        render_with_retry(b"no pdf", 0, accept_from(1))
