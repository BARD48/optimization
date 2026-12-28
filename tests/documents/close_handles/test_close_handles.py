import pytest

pdfium = pytest.importorskip("pypdfium2")

from velopt.bench.pdfs import make_pdf  # noqa: E402
from velopt.documents.close_handles import HandleClosed, open_document  # noqa: E402
from velopt.documents.close_handles.benchmark import SUITE  # noqa: E402


@pytest.fixture(scope="module")
def data():
    return make_pdf(["text"] * 4)


@pytest.fixture
def events(monkeypatch):
    """What the library is told to open and close, in order, with a number for each page."""
    seen, pages = [], {}

    def wrap(name, note):
        original = getattr(pdfium.raw, name)

        def spy(*arguments):
            if name.startswith("FPDF_Close"):
                note(arguments, None)
                return original(*arguments)
            result = original(*arguments)
            if result:
                note(arguments, result)
            return result

        monkeypatch.setattr(pdfium.raw, name, spy)

    def address(handle):
        return pdfium.raw.ctypes.cast(handle, pdfium.raw.ctypes.c_void_p).value

    def loaded(arguments, result):
        pages[address(result)] = arguments[1]
        seen.append(f"open {arguments[1]}")

    wrap("FPDF_LoadMemDocument64", lambda arguments, result: seen.append("open document"))
    wrap("FPDF_CloseDocument", lambda arguments, result: seen.append("close document"))
    wrap("FPDF_LoadPage", loaded)
    wrap("FPDF_ClosePage", lambda a, result: seen.append(f"close {pages[address(a[0])]}"))
    return seen


def test_pages_close_at_the_end_of_their_block_and_before_the_document(data, events):
    with open_document(data) as document:
        for index in (0, 2):
            with document.page(index) as page:
                assert page.native.get_size() == (595, 842)
                assert document.open_handles == 2
            assert document.open_handles == 1
    assert events == ["open document", "open 0", "close 0", "open 2", "close 2", "close document"]
    assert document.open_handles == 0


def test_forgotten_pages_are_closed_last_opened_first(data, events):
    with open_document(data) as document:
        for index in (3, 1, 2):
            document.page(index)
        assert document.open_handles == 4
    assert events[4:] == ["close 2", "close 1", "close 3", "close document"]


def test_an_error_in_the_block_closes_everything(data, events):
    with pytest.raises(KeyError), open_document(data) as document, document.page(1):
        document.page(0)
        raise KeyError("work failed")
    assert events[-3:] == ["close 1", "close 0", "close document"]
    assert document.open_handles == 0


def test_use_after_closing_is_a_clear_error(data):
    with open_document(data) as document:
        with document.page(0) as page:
            pass
        with pytest.raises(HandleClosed, match="page 0 is closed"):
            page.native  # noqa: B018
        kept = document.page(1)
    with pytest.raises(HandleClosed, match="page 1 is closed"):
        kept.native  # noqa: B018
    with pytest.raises(HandleClosed, match="document is closed"):
        document.native  # noqa: B018
    with pytest.raises(HandleClosed, match="document is closed"):
        document.page(0)
    assert len(document) == 4


def test_closing_twice_and_in_the_wrong_order_does_nothing(data, events):
    document = open_document(data)
    page = document.page(0)
    page.close()
    page.close()
    other = document.page(1)
    document.close()
    other.close()
    document.close()
    assert events == ["open document", "open 0", "close 0", "open 1", "close 1", "close document"]


def test_the_same_page_may_be_open_twice(data):
    with open_document(data) as document, document.page(0) as one, document.page(0) as other:
        assert one is not other and document.open_handles == 3
        one.close()
        assert other.native.get_size() == (595, 842)


def test_a_text_page_is_closed_with_its_page(data):
    with open_document(data) as document:
        with document.page(0) as page:
            textpage = page.native.get_textpage()
            assert textpage.count_chars() > 0
        assert not textpage.raw


def test_a_failure_to_open_leaves_nothing_open(data, events):
    with pytest.raises(pdfium.PdfiumError):
        open_document(b"no pdf")
    assert events == []
    with open_document(data) as document:
        for index in (4, -1):
            with pytest.raises(IndexError, match="there is no page"):
                document.page(index)
        assert document.open_handles == 1


def test_a_page_that_closes_with_an_error_does_not_keep_the_document_open(data, events):
    with pytest.raises(OSError, match="broken"), open_document(data) as document:
        page = document.page(0)
        original = page.native.close

        def broken():
            original()
            raise OSError("broken")

        page.native.close = broken
    assert events[-1] == "close document" and document.open_handles == 0


def test_the_file_can_be_deleted_afterwards(data, tmp_path):
    path = tmp_path / "document.pdf"
    path.write_bytes(data)
    with open_document(path) as document, document.page(3) as page:
        assert page.index == 3
    path.unlink()
    with pytest.raises(FileNotFoundError):
        open_document(path)


def test_the_benchmark_sees_the_difference(data):
    collector, scopes = (variant.run(data) for variant in SUITE.variants)
    assert collector.results == scopes.results
    assert (collector.open_pages, scopes.open_pages) == (4, 1)
