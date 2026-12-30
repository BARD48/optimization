import pytest

pdfium = pytest.importorskip("pypdfium2")

from velopt.bench.pdfs import Page, make_pdf, page_lines  # noqa: E402
from velopt.documents.bulk_text import baseline, page_text  # noqa: E402


def both(page):
    with pdfium.PdfDocument(make_pdf([page])) as document:
        opened = document[0]
        texts = page_text(opened), baseline.page_text(opened)
        opened.close()
    return texts


@pytest.mark.parametrize(
    "lines",
    [
        ["Plain ASCII, digits 0123456789."],
        ["One", "Two", "Three"],
        ["Çok güzel, naïve café, Åse, ñandú, straße"],
        ["“Quoted” – 50 € … ™"],
        ["(brackets) [square] {curly} \\ backslash"],
        ["a-b well-known", "word"],
        ["x"],
    ],
)
def test_the_text_is_the_known_text_and_that_of_the_loop(lines):
    text, one_by_one = both(Page(lines=lines))
    assert text == one_by_one == "\r\n".join(lines)


@pytest.mark.parametrize(
    "lines",
    [["a hyphen-", "ated word"], ["double  space", "  indented"], ["one", "", "two"], ["-"]],
)
def test_what_the_library_rewrites_is_the_same_both_ways(lines):
    text, one_by_one = both(Page(lines=lines))
    assert text == one_by_one != ""


def test_a_divided_word_can_be_joined():
    text, _ = both(Page(lines=["a hyphen-", "ated word"]))
    assert text.replace("\x02", "") == "a hyphenated word"


@pytest.mark.parametrize("page", [Page(lines=()), Page("scan", pixels=(20, 20))])
def test_a_page_without_text_gives_an_empty_string(page):
    assert both(page) == ("", "")


def test_whole_documents_agree():
    with pdfium.PdfDocument(make_pdf(["text", "mixed", "scan", "text"], seed=5)) as document:
        texts = [page_text(page) for page in document]
        assert texts == [baseline.page_text(page) for page in document]
    assert texts[0] == "\r\n".join(page_lines(0, seed=5))
    assert texts[2] == ""


def test_the_number_of_calls_does_not_grow_with_the_text(monkeypatch):
    calls = []
    for name in dir(pdfium.raw):
        if name.startswith("FPDFText_"):
            original = getattr(pdfium.raw, name)

            def spy(*arguments, original=original, name=name):
                calls.append(name)
                return original(*arguments)

            monkeypatch.setattr(pdfium.raw, name, spy)
    counts = []
    for count in (1, 40):
        with pdfium.PdfDocument(make_pdf([Page(lines=["word " * 8] * count)])) as document:
            calls.clear()
            page_text(document[0])
            counts.append(len(calls))
    assert counts[0] == counts[1] < 10


def test_the_text_handle_is_closed_even_after_an_error(monkeypatch):
    closed = []
    original = pdfium.PdfTextPage.close
    monkeypatch.setattr(
        pdfium.PdfTextPage, "close", lambda self, *a, **k: closed.append(1) or original(self)
    )
    with pdfium.PdfDocument(make_pdf(["text"])) as document:
        page = document[0]
        page_text(page)
        assert len(closed) == 1

        def broken(self):
            raise pdfium.PdfiumError("no text")

        monkeypatch.setattr(pdfium.PdfTextPage, "get_text_range", broken)
        with pytest.raises(pdfium.PdfiumError, match="no text"):
            page_text(page)
        assert len(closed) == 2
        page.close()
