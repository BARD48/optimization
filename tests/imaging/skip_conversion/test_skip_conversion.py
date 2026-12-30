import io
import random

import pytest

Image = pytest.importorskip("PIL.Image")

from velopt.imaging.skip_conversion import baseline, ensure_mode  # noqa: E402
from velopt.imaging.skip_conversion.benchmark import STEPS, SUITE  # noqa: E402

MODES = ["1", "L", "LA", "P", "RGB", "RGBA", "CMYK"]


def picture(mode, width=9, height=7):
    noise = random.Random(mode).randbytes(width * height * 4)
    plain = Image.frombytes("RGBA", (width, height), noise)
    return plain if mode == "RGBA" else plain.convert("RGB").convert(mode)


def seen(image):
    return image.size, image.mode, image.getpalette(), image.tobytes()


@pytest.mark.parametrize("mode", MODES)
def test_the_right_mode_gives_the_same_object(mode):
    image = picture(mode)
    before = seen(image)
    assert ensure_mode(image, mode) is image
    assert seen(image) == before == seen(baseline.ensure_mode(image, mode))


@pytest.mark.parametrize("wanted", ["L", "LA", "RGB", "RGBA"])
@pytest.mark.parametrize("mode", MODES)
def test_every_other_case_is_the_library_conversion(mode, wanted):
    image = picture(mode)
    before = seen(image)
    result = ensure_mode(image, wanted)
    assert result.mode == wanted and seen(result) == seen(image.convert(wanted))
    assert (result is image) == (mode == wanted)
    assert seen(image) == before


def test_a_transparent_palette_colour_becomes_alpha():
    image = Image.new("P", (2, 1))
    image.putpalette([255, 0, 0, 0, 0, 255])
    image.putpixel((1, 0), 1)
    image.info["transparency"] = 1
    assert ensure_mode(image, "P") is image
    assert ensure_mode(image, "RGBA").tobytes() == bytes([255, 0, 0, 255, 0, 0, 255, 0])
    assert ensure_mode(image, "RGB").tobytes() == bytes([255, 0, 0, 0, 0, 255])


def test_alpha_is_dropped_and_not_blended():
    image = Image.new("RGBA", (1, 1), (10, 20, 30, 0))
    assert ensure_mode(image, "RGB").tobytes() == bytes([10, 20, 30])


def test_a_lazily_opened_file_may_be_closed_afterwards():
    file = io.BytesIO()
    picture("RGB").save(file, "PNG")
    opened = Image.open(file)
    result = ensure_mode(opened, "RGB")
    file.close()
    assert result is opened and result.tobytes() == picture("RGB").tobytes()


def test_a_damaged_file_is_an_error_even_if_the_mode_fits():
    file = io.BytesIO()
    picture("RGB", 50, 50).save(file, "PNG")
    with (
        Image.open(io.BytesIO(file.getvalue()[:200])) as opened,
        pytest.raises((OSError, SyntaxError)),
    ):
        ensure_mode(opened, "RGB")


def test_an_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        ensure_mode(picture("RGB"), "XYZ")


def test_only_the_grey_page_makes_a_new_image():
    pages = [picture("RGB"), picture("RGB"), picture("L")]
    always, needed = (variant.run(pages) for variant in SUITE.variants)
    assert always.new_images == len(pages) * STEPS
    assert needed.new_images == 1
