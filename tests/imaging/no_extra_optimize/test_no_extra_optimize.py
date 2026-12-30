import io
import random

import pytest

Image = pytest.importorskip("PIL.Image")

from velopt.imaging.no_extra_optimize import baseline, save_png  # noqa: E402
from velopt.imaging.no_extra_optimize.benchmark import pages, same_pixels  # noqa: E402


def picture(mode, width, height):
    colours = random.Random(f"{mode}{width}{height}")
    plain = Image.frombytes("RGBA", (width, height), colours.randbytes(width * height * 4))
    return plain.convert("RGB").convert(mode) if mode == "P" else plain.convert(mode)


def reopened(data):
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        return image


@pytest.mark.parametrize("size", [(1, 1), (1, 7), (33, 2), (61, 40)])
@pytest.mark.parametrize("mode", ["1", "L", "LA", "P", "RGB", "RGBA", "I;16"])
def test_the_pixels_are_those_of_the_baseline_and_of_the_image(mode, size):
    image = Image.new(mode, size, 700) if mode == "I;16" else picture(mode, *size)
    ours, usual = reopened(save_png(image)), reopened(baseline.save_png(image))
    assert ours.format == "PNG" and ours.size == size
    if mode == "P":  # the switch may renumber the palette; the colours are what counts
        assert ours.convert("RGB").tobytes() == usual.convert("RGB").tobytes()
        assert ours.convert("RGB").tobytes() == image.convert("RGB").tobytes()
    else:
        assert ours.mode == usual.mode
        assert ours.tobytes() == usual.tobytes() == image.tobytes()


def test_every_level_holds_the_same_pixels_and_level_0_stores_them():
    page = pages(120, 90)[0]
    files = [save_png(page, level=level) for level in range(10)]
    assert all(same_pixels([files[0]], [data]) for data in files)
    assert len(files[0]) > 120 * 90 * 3 > len(files[6])
    assert len(files[9]) <= len(files[1])


def test_the_level_is_applied_and_not_replaced_by_the_strongest():
    page = pages(200, 150)[0]
    assert save_png(page, level=1) != save_png(page, level=9)
    assert len(baseline.save_png(page)) <= len(save_png(page, level=1))


def test_transparent_colour_and_colour_profile_are_kept():
    image = picture("P", 20, 20)
    image.info["transparency"] = 3
    image.info["icc_profile"] = b"made-up profile"
    read = reopened(save_png(image))
    assert read.info["icc_profile"] == b"made-up profile"
    assert read.convert("RGBA").tobytes() == image.convert("RGBA").tobytes()


def test_the_image_is_left_alone():
    image = picture("RGB", 9, 9)
    before = image.tobytes(), dict(image.info)
    save_png(image)
    assert (image.tobytes(), dict(image.info)) == before


@pytest.mark.parametrize("level", [-1, 10])
def test_a_level_outside_the_range_is_refused(level):
    with pytest.raises(ValueError, match="level"):
        save_png(Image.new("L", (1, 1)), level=level)


def test_a_mode_png_cannot_hold_is_an_error():
    with pytest.raises(OSError, match="CMYK"):
        save_png(Image.new("CMYK", (2, 2)))
