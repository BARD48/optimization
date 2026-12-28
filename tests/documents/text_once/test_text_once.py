import threading

import pytest

pdfium = pytest.importorskip("pypdfium2")

from velopt.bench.pdfs import Page, make_pdf  # noqa: E402
from velopt.documents.text_once import DocumentText, baseline  # noqa: E402


@pytest.fixture(scope="module")
def data():
    return make_pdf(["text", "scan", "mixed", Page(lines=["Größe: 5"]), "text"])


@pytest.fixture
def handles(monkeypatch):
    """Open documents and pages, counted where PDFium opens and closes them."""
    count = {"document": 0, "page": 0, "text": 0}
    for name, kind, change in (
        ("FPDF_LoadMemDocument64", "document", 1),
        ("FPDF_CloseDocument", "document", -1),
        ("FPDF_LoadPage", "page", 1),
        ("FPDF_ClosePage", "page", -1),
        ("FPDFText_LoadPage", "text", 1),
    ):
        original = getattr(pdfium.raw, name)

        def spy(*arguments, original=original, kind=kind, change=change):
            result = original(*arguments)
            if change < 0 or result:
                count[kind] += change
            return result

        monkeypatch.setattr(pdfium.raw, name, spy)
    return count


def test_every_page_is_that_of_a_fresh_extraction(data):
    fresh = baseline.DocumentText(data)
    with DocumentText(data) as text:
        assert len(text) == len(fresh) == 5
        assert list(text) == list(fresh)
        assert text[3] == "Größe: 5" and text[1] == ""
    fresh.close()


def test_a_page_is_extracted_once_however_often_it_is_read(data, handles):
    text = DocumentText(data)
    assert text.extractions == 0 and handles["text"] == 0
    for _ in range(4):
        assert text[0] is text[0]
    assert text[-5] is text[0]
    assert text.extractions == handles["text"] == 1
    for _ in range(3):
        list(text)
    assert text.extractions == handles["text"] == 5


def test_the_document_is_closed_with_the_last_page_read(data, handles):
    text = DocumentText(data)
    for index in (3, 0, 1, 4):
        text[index]
        assert handles["document"] == 1 and handles["page"] == 0
    text[2]
    assert handles["document"] == 0
    assert "Größe" in text[3]
    text.close()
    assert handles["document"] == 0


def test_closing_early_keeps_what_was_read(data, handles):
    with DocumentText(data) as text:
        first = text[0]
    assert handles["document"] == handles["page"] == 0
    assert text[0] is first
    with pytest.raises(ValueError, match="before page 4"):
        text[-1]
    text.close()


def test_many_threads_extract_each_page_once(data):
    text, together = DocumentText(data), threading.Barrier(8)
    seen = []

    def read(offset):
        together.wait(10)
        seen.append([text[(n + offset) % 5] for n in range(5)][-offset % 5 :])

    threads = [threading.Thread(target=read, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert len(seen) == 8 and text.extractions == 5
    assert all(pages[0] is text[0] for pages in seen)


def test_a_failed_extraction_is_tried_again(data, handles, monkeypatch):
    original, failures = pdfium.PdfTextPage.get_text_range, [1]

    def sometimes(self):
        if failures.pop() if failures else 0:
            raise pdfium.PdfiumError("not now")
        return original(self)

    monkeypatch.setattr(pdfium.PdfTextPage, "get_text_range", sometimes)
    with DocumentText(data) as text:
        with pytest.raises(pdfium.PdfiumError, match="not now"):
            text[0]
        assert text.extractions == 0 and handles["page"] == 0
        assert text[0] and text.extractions == 1


def test_an_index_beyond_the_pages_is_an_index_error(data):
    with DocumentText(data) as text:
        for index in (5, -6):
            with pytest.raises(IndexError):
                text[index]


def test_a_shared_lock_is_used(data):
    lock = threading.Lock()
    text = DocumentText(data, lock=lock)
    done = threading.Event()
    with lock:
        reader = threading.Thread(target=lambda: (text[0], done.set()))
        reader.start()
        assert not done.wait(0.03)
    reader.join(10)
    assert done.is_set()
    text.close()


def test_no_pdf_is_an_error():
    with pytest.raises(pdfium.PdfiumError):
        DocumentText(b"no pdf")
