import pytest

pdfium = pytest.importorskip("pypdfium2")
pytest.importorskip("PIL")

from velopt.bench.pdfs import Page, make_pdf  # noqa: E402
from velopt.documents.render_on_need import (  # noqa: E402
    ImageDecision,
    baseline,
    needs_image,
    read_pages,
)
from velopt.documents.render_on_need.benchmark import SUITE, Outcome, nothing_lost  # noqa: E402

SENTENCE = "Every sentence here is readable, and there are enough of them. "


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (None, "text could not be read"),
        ("", "no text"),
        (" \r\n\t\u00a0 ", "no text"),
        ("Page 12", "too little text"),
        (". " * 900, "too little text"),
        ("\x01\x02\x03" * 100, "too little text"),
        ("\ufffd" * 100 + SENTENCE, "unreadable signs"),
        ("\ue001\ue002 word " * 60, "unreadable signs"),
        ("\x03abc" * 60, "unreadable signs"),
    ],
)
def test_in_doubt_the_page_is_rendered(text, reason):
    assert needs_image(text) == ImageDecision(True, reason)


@pytest.mark.parametrize(
    "text",
    [
        SENTENCE,
        "1,250.00 | 17 % | 4.5 kg | " * 10,
        "Çok güzel bir gün, şimdi ağaçların altında oturuyoruz ve çay içiyoruz.",
        "これは十分に長い文章です。" * 8,
        "هذا نص طويل بما فيه الكفاية " * 5,
        SENTENCE + "\ufffe",
    ],
)
def test_readable_text_of_any_script_is_enough(text):
    assert needs_image(text) == ImageDecision(False, "enough text")


def test_both_limits_are_exact():
    assert needs_image("a" * 49).render and not needs_image("a" * 50).render
    assert not needs_image("a b " * 5, min_characters=10).render
    text = "a" * 95 + "\x01" * 5
    assert not needs_image(text).render
    assert needs_image(text + "\x01").render
    assert not needs_image("a" * 50 + "\x01" * 500, min_readable=0).render
    assert needs_image("a" * 5000 + "\x01", min_readable=1).render


@pytest.mark.parametrize(
    "options", [{"min_characters": 0}, {"min_readable": 1.1}, {"min_readable": -0.1}]
)
def test_wrong_limits_are_refused(options):
    with pytest.raises(ValueError, match="min_characters"):
        needs_image("x", **options)


def test_only_pages_without_enough_text_are_rendered():
    pages = ["text", "scan", Page("mixed", lines=["7"]), Page(lines=()), "text"]
    data = make_pdf(pages)
    read = list(read_pages(data, scale=0.5))
    usual = list(baseline.read_pages(data, scale=0.5))
    assert [page.index for page in read] == [0, 1, 2, 3, 4]
    assert [page.decision.render for page in read] == [False, True, True, True, False]
    assert [page.text for page in read] == [page.text for page in usual]
    for page, full in zip(read, usual, strict=True):
        assert (page.image is None) == (not page.decision.render)
        if page.image is not None:
            assert page.image.mode == "RGB"
            assert page.image.tobytes() == full.image.tobytes()


def test_the_limits_reach_the_check():
    data = make_pdf([Page(lines=["seven words are on this one page"])])
    assert next(read_pages(data)).image is not None
    assert next(read_pages(data, min_characters=10)).image is None


def test_a_text_layer_that_fails_leads_to_an_image(monkeypatch):
    def broken(self):
        raise pdfium.PdfiumError("no text")

    monkeypatch.setattr(pdfium.PdfPage, "get_textpage", broken)
    [page] = read_pages(make_pdf(["text"]), scale=0.5)
    assert page.text is None and page.image is not None
    assert page.decision.reason == "text could not be read"


def test_a_rendering_error_is_raised_and_everything_is_closed(monkeypatch):
    closed = []
    for name in ("FPDF_ClosePage", "FPDF_CloseDocument"):
        original = getattr(pdfium.raw, name)
        monkeypatch.setattr(
            pdfium.raw, name, lambda handle, o=original, n=name: closed.append(n) or o(handle)
        )

    def broken(self, **options):
        raise pdfium.PdfiumError("no image")

    pages = read_pages(make_pdf(["text", "scan", "text"]))
    assert next(pages).image is None
    pages.close()
    assert closed == ["FPDF_ClosePage", "FPDF_CloseDocument"]
    monkeypatch.setattr(pdfium.PdfPage, "render", broken)
    with pytest.raises(pdfium.PdfiumError, match="no image"):
        list(read_pages(make_pdf(["scan"])))
    assert closed == ["FPDF_ClosePage", "FPDF_CloseDocument"] * 2


def test_the_comparison_notices_a_lost_scan():
    document = SUITE.datasets["small"]()
    usual, needed = (variant.run(document) for variant in SUITE.variants)
    assert nothing_lost(usual, needed)
    scan = needed.pages[2]
    needed.pages[2] = type(scan)(scan.index, scan.text, scan.decision, None)
    assert not nothing_lost(usual, Outcome(needed.pure_text, needed.pages))
