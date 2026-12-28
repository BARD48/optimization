import io
import random

import pytest

Image = pytest.importorskip("PIL.Image")

from experiments.imaging.pixel_key import baseline, pixel_key  # noqa: E402
from experiments.imaging.pixel_key.benchmark import (  # noqa: E402
    SUITE,
    Lookups,
    files,
    never_mixed_up,
)


def saved(image, kind="PNG", **options):
    output = io.BytesIO()
    image.save(output, kind, **options)
    return output.getvalue()


def picture(mode="RGB", size=(23, 17), seed=1):
    noise = random.Random(seed).randbytes(size[0] * size[1] * 4)
    return Image.frombytes("RGBA", size, noise).convert(mode)


@pytest.mark.parametrize("mode", ["1", "L", "RGB", "RGBA", "LA"])
def test_the_key_is_the_same_for_every_encoder_setting(mode):
    image = picture(mode)
    written = [saved(image, compress_level=level) for level in (0, 1, 9)]
    written.append(saved(image, "TIFF"))
    assert len({pixel_key(data) for data in written}) == 1
    # Two levels may give the same bytes, depending on the library; the formats never do.
    assert 1 < len({baseline.pixel_key(data) for data in written}) == len(set(written))


def test_a_renumbered_palette_is_the_same_picture():
    one, other = Image.new("P", (2, 1)), Image.new("P", (2, 1))
    one.putpalette([255, 0, 0, 0, 0, 255])
    other.putpalette([0, 0, 255, 255, 0, 0])
    one.putpixel((1, 0), 1)
    other.putpixel((0, 0), 1)
    assert pixel_key(saved(one)) == pixel_key(saved(other))
    assert pixel_key(saved(one)) == pixel_key(saved(one.convert("RGB")))


def test_the_same_numbers_with_other_colours_are_another_picture():
    one, other = Image.new("P", (2, 1)), Image.new("P", (2, 1))
    one.putpalette([255, 0, 0])
    other.putpalette([0, 255, 0])
    assert pixel_key(saved(one)) != pixel_key(saved(other))


def test_a_transparent_colour_counts():
    image = picture("L")
    plain, see_through = saved(image), saved(image, transparency=image.getpixel((0, 0)))
    assert pixel_key(plain) != pixel_key(see_through)


def test_every_visible_change_changes_the_key():
    image = picture()
    changed = image.copy()
    r, g, b = changed.getpixel((22, 16))
    changed.putpixel((22, 16), (r, g, b ^ 1))
    flat = Image.new("L", (6, 4))
    variants = [
        image,
        changed,
        image.convert("L"),
        image.convert("RGBA"),
        flat,
        Image.new("L", (4, 6)),
        Image.new("L", (24, 1)),
        Image.new("L", (6, 5)),
    ]
    assert len({pixel_key(saved(one)) for one in variants}) == len(variants)


def test_metadata_does_not_count():
    image = picture()
    assert pixel_key(saved(image, dpi=(300, 300))) == pixel_key(saved(image))


def test_it_finds_the_repeats_and_never_joins_two_pictures():
    given = files(40, 30)
    usual, pixels = (variant.run(given) for variant in SUITE.variants)
    assert usual.hits == 0 and pixels.hits == 8
    assert never_mixed_up(usual, pixels)
    assert not never_mixed_up(usual, Lookups(pixels.pictures, ["same"] * len(pixels.keys)))


def test_damaged_data_is_an_error():
    with pytest.raises(OSError):
        pixel_key(b"nothing")
    with pytest.raises(OSError):
        pixel_key(saved(picture(size=(200, 200)))[:500])
