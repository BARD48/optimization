import runpy
import sys

import pytest

pdfium = pytest.importorskip("pypdfium2")
pytest.importorskip("PIL")

from velopt.bench.pdfs import KINDS, Page, make_pdf  # noqa: E402
from velopt.documents.native_channel_order import (  # noqa: E402
    baseline,
    optimized,
    render_rgb,
)


def coloured(red, green, blue):
    """A page of one colour: the empty text of a generated page is replaced by a filled box."""
    data = make_pdf([Page(lines=(), width=40, height=30)])
    empty = data[data.index(b"BT /F1") : data.index(b"ET") + 2]
    paint = f"{red} {green} {blue} rg 0 0 40 30 re f".encode()
    return data.replace(empty, paint.ljust(len(empty)))


@pytest.mark.parametrize("dpi", [36, 72, 99.5, 150])
def test_the_bytes_are_those_of_the_conversion(dpi):
    pages = [Page(kind, width=201, height=283, pixels=(90, 120)) for kind in KINDS]
    with pdfium.PdfDocument(make_pdf(pages)) as document:
        for page in document:
            direct, converted = render_rgb(page, dpi=dpi), baseline.render_rgb(page, dpi=dpi)
            assert direct == converted
            assert len(direct.pixels) == direct.stride * direct.height
            assert len(set(bytes(direct.pixels))) > 1


def test_red_comes_first():
    with pdfium.PdfDocument(coloured(1, 0.4, 0)) as document:
        page = render_rgb(document[0], dpi=72)
    assert (page.width, page.height, page.stride) == (40, 30, 120)
    assert tuple(page.pixels[:3]) == (255, 102, 0)
    assert bytes(page.pixels) == bytes((255, 102, 0)) * (40 * 30)


@pytest.mark.parametrize(("dpi", "size"), [(72, (40, 30)), (144, (80, 60)), (73, (41, 31))])
def test_the_resolution_is_the_one_that_was_asked_for(dpi, size):
    with pdfium.PdfDocument(coloured(0, 0, 1)) as document:
        page = render_rgb(document[0], dpi=dpi)
    assert (page.width, page.height) == size


def test_the_pixels_outlive_page_and_document():
    document = pdfium.PdfDocument(coloured(0, 1, 0))
    page = document[0]
    result = render_rgb(page)
    page.close()
    document.close()
    assert set(bytes(result.pixels[1::3])) == {255}


@pytest.mark.parametrize("dpi", [0, -1, float("nan")])
def test_a_resolution_that_is_not_positive_is_refused(dpi):
    with (
        pdfium.PdfDocument(coloured(0, 0, 0)) as document,
        pytest.raises(ValueError, match="dpi"),
    ):
        render_rgb(document[0], dpi=dpi)


def test_it_works_without_an_image_library(monkeypatch):
    for name in ("PIL", "PIL.Image"):
        monkeypatch.setitem(sys.modules, name, None)
    alone = runpy.run_path(optimized.__file__)
    with pdfium.PdfDocument(coloured(1, 0, 0)) as document:
        page = alone["render_rgb"](document[0], dpi=72)
    assert tuple(page.pixels[:3]) == (255, 0, 0)
