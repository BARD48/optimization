import io
import random

import pytest

pdfium = pytest.importorskip("pypdfium2")
pytest.importorskip("PIL")

from velopt.bench.pdfs import Page, make_pdf  # noqa: E402
from velopt.documents.crop_region import render_region  # noqa: E402
from velopt.documents.unexplained_ink import (  # noqa: E402
    InkRegions,
    baseline,
    find_regions,
    find_unexplained,
)
from velopt.documents.unexplained_ink.benchmark import SUITE, Outcome, nothing_lost  # noqa: E402

WIDTH, HEIGHT = 200, 160


def image(*inked, stride=WIDTH):
    grey = bytearray(b"\xff" * (stride * HEIGHT))
    for x0, y0, x1, y1 in inked:
        for y in range(y0, y1):
            grey[y * stride + x0 : y * stride + x1] = bytes(x1 - x0)
    return bytes(grey)


def find(grey, characters=(), rulings=(), **options):
    return find_regions(grey, WIDTH, HEIGHT, characters, rulings, **options)


def inside(box, outer):
    return outer[0] <= box[0] and outer[1] <= box[1] and box[2] <= outer[2] and box[3] <= outer[3]


LETTERS = [(10 + 8 * n, 10, 16 + 8 * n, 20) for n in range(20)]
DRAWING = (40, 60, 121, 111)


def test_white_text_and_drawing():
    assert find(image()) == InkRegions((), (), 0, 0)
    assert find(image(*LETTERS), LETTERS) == InkRegions((), (), 0, 0)
    found = find(image(*LETTERS, DRAWING), LETTERS)
    assert len(found.regions) == 1 and inside(DRAWING, found.regions[0])
    assert inside(found.regions[0], (36, 56, 124, 112))
    assert found.boxes_without_ink == 0 and not found.specks


def test_without_a_text_layer_all_content_is_returned():
    found = find(image(*LETTERS, DRAWING))
    assert len(found.regions) == 2
    for box in [*LETTERS, DRAWING]:
        assert any(inside(box, region) for region in found.regions)


def test_missing_and_wrong_boxes_are_reported():
    found = find(image(*LETTERS), LETTERS[:10])
    assert len(found.regions) == 1 and all(inside(box, found.regions[0]) for box in LETTERS[10:])
    moved = [(x0, y0 + 80, x1, y1 + 80) for x0, y0, x1, y1 in LETTERS]
    found = find(image(*LETTERS), moved)
    assert found.boxes_without_ink == len(LETTERS)
    assert all(any(inside(box, region) for region in found.regions) for box in LETTERS)
    # one box over the whole page must not explain the page
    found = find(image(*LETTERS, DRAWING), [(0, 0, WIDTH, HEIGHT)])
    assert found.oversized_boxes == 1 and len(found.regions) == 2


def test_specks_are_kept_apart_and_rulings_explain_lines():
    found = find(image((5, 5, 6, 6), DRAWING))
    assert found.specks == ((4, 4, 8, 8),) and len(found.regions) == 1
    lines = [(0, 30, 200, 31), (0, 50, 200, 51), (100, 30, 101, 51)]
    assert find(image(*lines)).regions
    assert find(image(*lines), rulings=lines) == InkRegions((), (), 0, 0)


def test_margin_threshold_stride_and_overlaps():
    assert find(image((10, 10, 22, 20)), [(11, 11, 21, 19)]).regions
    assert not find(image((10, 10, 22, 20)), [(11, 11, 21, 19)], margin=1).regions
    light = bytes(229 if value == 0 else value for value in image(DRAWING))
    assert find(light).regions and not find(light, dark=229).regions
    assert find(image(DRAWING, stride=208), stride=208) == find(image(DRAWING))
    # an L and a bar in its corner: the boxes overlap and become one
    found = find(image((0, 0, 100, 4), (0, 0, 4, 100), (50, 50, 90, 54)))
    assert found.regions == ((0, 0, 100, 100),)


def rectangle(draw):
    x, y = draw.randrange(WIDTH - 1), draw.randrange(HEIGHT - 1)
    return (x, y, min(WIDTH, x + draw.randint(1, 30)), min(HEIGHT, y + draw.randint(1, 30)))


def test_no_ink_is_ever_lost():
    draw = random.Random(2)
    for _ in range(150):
        inked = [rectangle(draw) for _ in range(draw.randrange(8))]
        boxes = [rectangle(draw) for _ in range(draw.randrange(8))]
        cell, gap, least = draw.randint(1, 9), draw.randrange(4), draw.randint(1, 4)
        found = find(image(*inked), boxes, cell=cell, gap=gap, min_cells=least)
        covered = image(*boxes, *found.regions, *found.specks)
        ink = int.from_bytes(image(*inked), "big")
        # ink is 0 and paper 255: a lost pixel is 0 in the first and 255 in the second
        lost = ~ink & int.from_bytes(covered, "big")
        assert lost == 0, (inked, boxes, cell, gap, least)


@pytest.mark.parametrize(
    "options",
    [{"cell": 0}, {"gap": -1}, {"min_cells": 0}, {"dark": 0}, {"margin": -1}, {"stride": 10}],
)
def test_wrong_arguments_are_refused(options):
    with pytest.raises(ValueError):
        find(image(), **options)
    with pytest.raises(ValueError, match="size"):
        find_regions(b"", 3, 3)


def pages_of(data, **options):
    with pdfium.PdfDocument(data) as document:
        return [find_unexplained(page, **options) for page in document]


@pytest.mark.parametrize("scale", [0.7, 1.0, 2.0])
def test_text_alone_needs_nothing(scale):
    accented = ["ÀÉÎÕÜ çñß gjpqy_ |{}[]() ‘quoted’ – …", "1,234.56 € ¼ ½ ° µ § ¶ @ # %"]
    for found in pages_of(make_pdf(["text", Page(lines=accented)]), scale=scale):
        assert (found.regions, found.specks, found.boxes_without_ink) == ((), (), 0)
        assert found.characters > 30


def test_a_picture_a_scan_and_an_empty_page():
    data = make_pdf([Page("mixed", pixels=(300, 420)), "scan", Page(lines=())])
    mixed, scan, empty = pages_of(data)
    assert mixed.regions and all(r.view[1] >= 416 for r in mixed.regions)
    assert max(r.view[3] for r in mixed.regions) > 800
    left, top, right, bottom = scan.regions[0].view
    assert (right - left) * (bottom - top) > 0.7 * 595 * 842 and scan.characters == 0
    assert (empty.regions, empty.specks) == ((), ())


RECTANGLE = (150.0, 300.0, 270.0, 360.0)  # left, bottom, right, top


def drawn(rotation, cropbox=None):
    """A page of text with a filled rectangle, cropped and turned."""
    text_page = make_pdf([Page(lines=["A line of text above the drawing."])])
    with pdfium.PdfDocument(text_page) as document:
        page = document[0]
        x0, y0, x1, y1 = RECTANGLE
        raw = pdfium.raw
        shape = raw.FPDFPageObj_CreateNewRect(x0, y0, x1 - x0, y1 - y0)
        raw.FPDFPageObj_SetFillColor(shape, 0, 0, 0, 255)
        raw.FPDFPath_SetDrawMode(shape, raw.FPDF_FILLMODE_ALTERNATE, False)
        raw.FPDFPage_InsertObject(page, shape)
        page.gen_content()
        if cropbox:
            page.set_cropbox(*cropbox)
        page.set_rotation(rotation)
        out = io.BytesIO()
        document.save(out)
    return out.getvalue()


@pytest.mark.parametrize("cropbox", [None, (37, 111, 500, 820)])
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_coordinates_with_crop_box_and_rotation(rotation, cropbox):
    with pdfium.PdfDocument(drawn(rotation, cropbox)) as document:
        page = document[0]
        found = find_unexplained(page)
        assert len(found.regions) == 1 and found.boxes_without_ink == 0
        region = found.regions[0]
        assert inside(RECTANGLE, region.page)
        assert inside(region.page, (141, 291, 279, 369))
        # the region, rendered finely by itself, shows the whole rectangle
        box = region.pixel_box(3.0, page.get_size())
        pixels = render_region(page, box, scale=3.0).packed()
        dark = sum(value < 128 for value in pixels[::3])
        assert dark == pytest.approx(120 * 60 * 9, rel=0.03)


def test_a_known_ruling_is_given_in_page_coordinates():
    [found] = pages_of(drawn(90, (37, 111, 500, 820)), rulings=[RECTANGLE])
    assert found.regions == ()


def test_unreadable_text_layer_leaves_everything_unexplained(monkeypatch):
    def broken(self):
        raise pdfium.PdfiumError("no text")

    monkeypatch.setattr(pdfium.PdfPage, "get_textpage", broken)
    [found] = pages_of(make_pdf(["text"]))
    assert found.regions and found.characters == 0


def test_the_baseline_is_the_whole_page_and_the_comparison_notices_a_loss():
    with pdfium.PdfDocument(drawn(90)) as document:
        [whole] = baseline.whole_page(document[0]).regions
        assert whole.view == (0, 0, 842, 595)
    data = SUITE.datasets["small"]()
    usual, ours = (variant.run(data) for variant in SUITE.variants)
    assert nothing_lost(usual, ours)
    assert ours.pages[0] == [] and ours.pages[1]
    assert not nothing_lost(usual, Outcome(data, [[], ours.pages[1][1:], ours.pages[2]]))
    assert not nothing_lost(usual, Outcome(data, [usual.pages[0], *ours.pages[1:]]))
    for options in ({"scale": 0}, {"margin": -1}):
        with pytest.raises(ValueError, match="scale"):
            pages_of(data, **options)
