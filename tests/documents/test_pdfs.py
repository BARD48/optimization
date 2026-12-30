import re

import pytest

from velopt.bench.pdfs import KINDS, Page, make_pdf, page_lines

pdfium = pytest.importorskip("pypdfium2")

SMALL = [Page(kind, pixels=(124, 175)) for kind in KINDS]


def test_every_offset_of_the_table_points_at_its_object():
    data = make_pdf(SMALL)
    start = int(re.search(rb"startxref\n(\d+)\n%%EOF\n$", data)[1])
    table = data[start:].split(b"trailer")[0].splitlines(keepends=True)
    assert table[0] == b"xref\n" and table[1] == b"0 %d\n" % (len(table) - 2)
    assert all(len(line) == 20 for line in table[2:])
    for number, line in enumerate(table[3:], start=1):
        assert data[int(line[:10]) :].startswith(b"%d 0 obj\n" % number)


def test_the_text_is_the_known_text():
    lines = ["Plain words.", "Çok güzel (é, ñ) \\ done"]
    with pdfium.PdfDocument(make_pdf([Page(lines=lines), "text", Page(lines=())])) as document:
        found = [page.get_textpage().get_text_range() for page in document]
    assert found[0] == "\r\n".join(lines)
    assert found[1] == "\r\n".join(page_lines(1))
    assert found[2] == ""


def test_the_kinds_hold_what_they_say():
    with pdfium.PdfDocument(make_pdf(KINDS)) as document:
        for kind, page in zip(KINDS, document, strict=True):
            pictures = list(page.get_objects([pdfium.raw.FPDF_PAGEOBJ_IMAGE]))
            characters = page.get_textpage().count_chars()
            assert bool(pictures) == (kind != "text")
            assert bool(characters) == (kind in ("text", "mixed"))


def test_it_is_the_same_on_every_run_and_differs_by_seed_and_page():
    assert make_pdf(SMALL) == make_pdf(SMALL) != make_pdf(SMALL, seed=2)
    assert page_lines(0) != page_lines(1)


def test_wrong_pages_are_refused():
    with pytest.raises(ValueError, match="at least one"):
        make_pdf([])
    with pytest.raises(ValueError, match="kind"):
        make_pdf(["poster"])
    with pytest.raises(ValueError):
        make_pdf([Page(lines=["漢字"])])
