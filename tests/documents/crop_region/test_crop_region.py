import math
import random

import pytest

pdfium = pytest.importorskip("pypdfium2")

from velopt.bench.pdfs import KINDS, Page, make_pdf  # noqa: E402
from velopt.documents.crop_region import baseline, render_region  # noqa: E402

WIDTH, HEIGHT = 241, 317


@pytest.fixture(scope="module")
def document():
    pages = [Page(kind, width=WIDTH, height=HEIGHT, pixels=(130, 170)) for kind in KINDS]
    with pdfium.PdfDocument(make_pdf(pages)) as opened:
        yield opened


def pixels_of_page(scale):
    return math.ceil(WIDTH * scale), math.ceil(HEIGHT * scale)


def whole(page, scale):
    """The full rendering, from which any box can be cut."""
    width, height = pixels_of_page(scale)
    image = baseline.render_region(page, (0, 0, width, height), scale=scale)
    rows = [bytes(image.pixels[y * image.stride :][: width * 3]) for y in range(height)]
    return lambda left, top, right, bottom: b"".join(
        row[left * 3 : right * 3] for row in rows[top:bottom]
    )


@pytest.mark.parametrize("scale", [0.7, 1.0, 150 / 72, 3.3])
@pytest.mark.parametrize("kind", range(len(KINDS)))
def test_random_boxes_equal_the_full_rendering(document, kind, scale):
    page, draw = document[kind], random.Random(f"{kind}{scale}")
    width, height = pixels_of_page(scale)
    cut = whole(page, scale)
    for _ in range(12):
        left, right = sorted(draw.sample(range(width + 1), 2))
        top, bottom = sorted(draw.sample(range(height + 1), 2))
        region = render_region(page, (left, top, right, bottom), scale=scale)
        assert (region.width, region.height) == (right - left, bottom - top)
        assert region.packed() == cut(left, top, right, bottom)


def test_corners_borders_single_pixels_and_the_whole_page(document):
    page, scale = document[2], 1.5
    width, height = pixels_of_page(scale)
    cut = whole(page, scale)
    for box in (
        (0, 0, width, height),
        (0, 0, 1, 1),
        (width - 1, height - 1, width, height),
        (0, height - 1, width, height),
        (width - 1, 0, width, height),
        (100, 60, 101, 61),
        (100, 0, 101, height),
    ):
        region = render_region(page, box, scale=scale)
        assert region.packed() == cut(*box)
        assert len(region.pixels) == (region.height - 1) * region.stride + region.width * 3
        assert baseline.render_region(page, box, scale=scale).packed() == cut(*box)


def test_only_region_and_margin_are_rendered(document, monkeypatch):
    sizes = []
    original = pdfium.PdfPage.render

    def render(self, **options):
        bitmap = original(self, **options)
        sizes.append((bitmap.width, bitmap.height))
        return bitmap

    monkeypatch.setattr(pdfium.PdfPage, "render", render)
    render_region(document[0], (100, 200, 140, 230), scale=2.0, margin=5)
    render_region(document[0], (100, 200, 140, 230), scale=2.0, margin=0)
    render_region(document[0], (0, 0, 40, 30), scale=2.0, margin=5)
    assert sizes == [(60, 50), (40, 30), (50, 40)]


def test_large_letters_need_a_large_margin():
    data = make_pdf([Page(lines=["Headline"], width=400, height=200)])
    data = data.replace(b"/F1 11 Tf", b"/F1 60 Tf")
    with pdfium.PdfDocument(data) as document:
        page = document[0]
        box = (90, 20, 200, 40)
        expected = baseline.render_region(page, box).packed()
        assert len(set(expected)) > 2  # there is a letter
        enough = render_region(page, box, margin=80).packed()
        cut = render_region(page, box, margin=0).packed()
        page.close()
    assert enough == expected
    # Without a margin only outlines may differ: most pixels are the same.
    assert sum(a != b for a, b in zip(cut, expected, strict=True)) < len(expected) / 4


def test_a_rotated_page_uses_its_visible_corner():
    with pdfium.PdfDocument(make_pdf([Page(width=200, height=100)])) as document:
        page = document[0]
        page.set_rotation(90)
        assert page.get_size() == (100, 200)
        box = (40, 20, 100, 180)
        expected = baseline.render_region(page, box, scale=2.0).packed()
        assert render_region(page, box, scale=2.0).packed() == expected
        assert len(set(expected)) > 2
        page.close()


def test_the_pixels_outlive_page_and_document():
    document = pdfium.PdfDocument(make_pdf([Page("scan", pixels=(20, 20))]))
    page = document[0]
    region = render_region(page, (10, 10, 60, 40))
    before = region.packed()
    page.close()
    document.close()
    assert region.packed() == before and len(before) == 50 * 30 * 3


@pytest.mark.parametrize(
    "box", [(5, 5, 5, 9), (5, 9, 9, 5), (-1, 0, 5, 5), (0, 0, WIDTH + 1, 5), (0, 0, 5, HEIGHT + 1)]
)
def test_a_box_that_is_empty_or_outside_is_refused(document, box):
    with pytest.raises(ValueError, match="not a region"):
        render_region(document[0], box)


@pytest.mark.parametrize("options", [{"scale": 0}, {"margin": -1}, {"scale": float("nan")}])
def test_wrong_numbers_are_refused(document, options):
    with pytest.raises(ValueError, match="scale must be"):
        render_region(document[0], (0, 0, 1, 1), **options)
