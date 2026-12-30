import random
import zlib

import pytest

from velopt.bench.data import raw_image
from velopt.imaging.adaptive_filter import baseline, choose_row_filter, optimized
from velopt.imaging.adaptive_filter.benchmark import decode, gradient, pages, same_pixels, write
from velopt.imaging.direct_png import encode_png


def test_the_subtraction_is_that_of_a_plain_loop():
    draw = random.Random(2)
    for length in (1, 2, 7, 64, 1000):
        here, above = draw.randbytes(length), draw.randbytes(length)
        expected = bytes((a - b) & 255 for a, b in zip(here, above, strict=True))
        assert optimized._minus_above(here, above) == expected
    edges = bytes([0, 0, 255, 255, 128, 127, 1])
    assert optimized._minus_above(edges, edges[::-1]) == bytes(
        (a - b) & 255 for a, b in zip(edges, edges[::-1], strict=True)
    )


@pytest.mark.parametrize("level", [1, 6])
def test_the_choice_gives_the_smaller_file_or_one_that_is_hardly_larger(level):
    for page in pages(240, 180):
        sizes = {
            name: len(encode_png(page.pixels, 240, 180, page.mode, level=level, row_filter=name))
            for name in ("none", "up")
        }
        chosen = choose_row_filter(page.pixels, page.stride, page.height, level=level)
        # A sample decides, and zlib implementations differ, so a close race may go either way.
        assert sizes[chosen] <= 1.1 * min(sizes.values()), (page.mode, chosen, sizes)


def test_text_and_gradient_want_different_filters():
    text, slope = raw_image("text", 320, 240), gradient(320, 240)
    assert choose_row_filter(text.pixels, text.stride, 240) == "none"
    assert choose_row_filter(slope.pixels, slope.stride, 240) == "up"


def test_the_pixels_come_back_whatever_was_chosen():
    images = pages(97, 61)
    chosen = write(choose_row_filter)(images)
    assert [decode(data) for data in chosen] == [image.pixels for image in images]
    assert same_pixels(write(baseline.choose_row_filter)(images), chosen)


def test_rows_outside_the_sample_cannot_change_the_choice():
    page, height = gradient(200, 400), 400
    used = {y for band in optimized._bands(height, 4, 16) for y in band}
    used |= {y - 1 for y in used if y}
    rows = [page.pixels[y * 200 : (y + 1) * 200] for y in range(height)]
    noise = random.Random(3)
    spoiled = b"".join(row if y in used else noise.randbytes(200) for y, row in enumerate(rows))
    assert spoiled != page.pixels
    assert choose_row_filter(spoiled, 200, height) == "up"


def test_the_work_does_not_grow_with_the_height(monkeypatch):
    counted = []

    class Counting:
        def __init__(self, level):
            self.inner = zlib.compressobj(level)

        def compress(self, data):
            counted.append(len(data))
            return self.inner.compress(data)

        def flush(self):
            return self.inner.flush()

    monkeypatch.setattr(optimized, "zlib", type("Zlib", (), {"compressobj": Counting}))
    row = bytes(range(50))
    for height in (64, 1_000, 20_000):
        counted.clear()
        choose_row_filter(row * height, 50, height)
        assert sum(counted) == 2 * 64 * 50


@pytest.mark.parametrize("height", [1, 2, 63, 64, 65, 1000])
def test_the_bands_stay_inside_the_image(height):
    for bands, rows in ((1, 1), (1, 16), (4, 16), (7, 3)):
        found = [y for band in optimized._bands(height, bands, rows) for y in band]
        assert len(found) == min(height, bands * rows)
        assert found == sorted(set(found)) and found[0] >= 0 and found[-1] < height


def test_padding_is_not_looked_at():
    slope, noise = gradient(100, 80), random.Random(5)
    rows = [slope.pixels[y * 100 : (y + 1) * 100] for y in range(80)]
    padded = b"".join(row + noise.randbytes(28) for row in rows)
    for pixels in (padded, padded[:-28]):
        assert choose_row_filter(pixels, 100, 80, stride=128) == "up"


def test_a_tie_and_a_single_row_need_no_filter():
    assert choose_row_filter(b"\0" * 500, 50, 10) == "none"
    assert choose_row_filter(bytes(range(200)), 200, 1) == "none"


@pytest.mark.parametrize(
    "wrong", [{"row_bytes": 0}, {"height": 0}, {"stride": 3}, {"bands": 0}, {"rows": 0}]
)
def test_wrong_sizes_are_refused(wrong):
    with pytest.raises(ValueError, match="at least 1"):
        choose_row_filter(b"x" * 40, **{"row_bytes": 4, "height": 10, **wrong})


def test_a_short_buffer_is_refused():
    with pytest.raises(ValueError, match="too few"):
        choose_row_filter(b"x" * 39, 4, 10)
