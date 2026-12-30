import io
from functools import lru_cache

import pytest

Image = pytest.importorskip("PIL.Image")

from PIL.JpegImagePlugin import JpegImageFile  # noqa: E402

from velopt.bench.data import raw_image  # noqa: E402
from velopt.imaging.thumbnail_draft import baseline, decode_reduced  # noqa: E402
from velopt.imaging.thumbnail_draft.benchmark import (  # noqa: E402
    TOLERANCE,
    difference,
    jpeg,
    same_preview,
    smooth,
)


@lru_cache
def noisy(kind, width, height):
    return Image.frombytes("RGB", (width, height), raw_image(kind, width, height).pixels)


@pytest.fixture
def decoded(monkeypatch):
    """The sizes the decoder really delivered."""
    sizes, original = [], JpegImageFile.draft

    def draft(self, mode, size):
        result = original(self, mode, size)
        sizes.append((size, self.size))
        return result

    monkeypatch.setattr(JpegImageFile, "draft", draft)
    return sizes


@pytest.mark.parametrize("size", [(400, 300), (301, 497), (600, 10), (3, 500), (255, 256)])
@pytest.mark.parametrize("longest", [1, 7, 100, 128])
@pytest.mark.parametrize("margin", [1, 2, 3])
def test_the_size_is_that_of_a_full_decode_and_never_too_little_is_decoded(
    decoded, size, longest, margin
):
    data = jpeg(smooth(*size))
    preview = decode_reduced(data, longest, margin=margin)
    assert preview.size == baseline.decode_reduced(data, longest).size
    assert max(preview.size) == min(longest, max(size))
    [(asked, delivered)] = decoded
    for side in (0, 1):
        assert delivered[side] >= min(asked[side], size[side])
        assert asked[side] == preview.size[side] * margin


def test_most_pixels_are_not_decoded(decoded):
    decode_reduced(jpeg(smooth(1600, 1200)), 100)
    decode_reduced(jpeg(smooth(1600, 1200)), 100, margin=2)
    assert [delivered for _, delivered in decoded] == [(400, 300), (200, 150)]


@pytest.mark.parametrize("kind", ["photo", "scan", "text"])
def test_the_difference_stays_within_the_stated_tolerance(kind):
    data = jpeg(noisy(kind, 640, 480))
    for longest in (60, 100, 160, 300):
        full, reduced = baseline.decode_reduced(data, longest), decode_reduced(data, longest)
        assert difference(full, reduced) <= TOLERANCE
        assert same_preview([full], [reduced])


def test_a_whole_page_of_text_stays_within_the_tolerance():
    data = jpeg(noisy("text", 1240, 1754))  # small letters: the hardest case
    for longest in (60, 90, 110, 146, 175, 200, 219, 290, 430):
        full, reduced = baseline.decode_reduced(data, longest), decode_reduced(data, longest)
        assert difference(full, reduced) <= TOLERANCE, longest


def test_a_photograph_differs_by_less_than_one_step():
    for picture in (noisy("photo", 640, 480), smooth(640, 480)):
        data = jpeg(picture)
        assert difference(baseline.decode_reduced(data, 120), decode_reduced(data, 120)) < 1


def test_the_comparison_notices_another_picture():
    one = decode_reduced(jpeg(smooth(400, 300)), 100)
    other = decode_reduced(jpeg(Image.new("RGB", (400, 300), "white")), 100)
    assert not same_preview([one], [other])
    assert not same_preview([one], [one.resize((99, 75))])
    assert not same_preview([one], [one.convert("L")])


@pytest.mark.parametrize("mode", ["L", "RGB", "CMYK"])
@pytest.mark.parametrize("options", [{}, {"progressive": True}])
def test_modes_and_progressive_files(mode, options):
    data = jpeg(smooth(500, 400).convert(mode), **options)
    preview = decode_reduced(data, 90)
    assert preview.mode == mode and preview.size == (90, 72)
    assert same_preview([baseline.decode_reduced(data, 90)], [preview])


def test_other_formats_give_exactly_the_same_preview():
    file = io.BytesIO()
    noisy("photo", 300, 200).save(file, "PNG")
    expected = baseline.decode_reduced(file.getvalue(), 80)
    assert decode_reduced(file.getvalue(), 80).tobytes() == expected.tobytes()


def test_a_small_image_keeps_its_size_and_is_usable_after_the_file_is_gone():
    data = jpeg(smooth(40, 30))
    preview = decode_reduced(data, 500)
    assert preview.size == (40, 30)
    assert preview.tobytes() == baseline.decode_reduced(data, 500).tobytes()


@pytest.mark.parametrize("arguments", [(0,), (-5,)])
def test_a_size_below_one_is_refused(arguments):
    with pytest.raises(ValueError, match="at least 1"):
        decode_reduced(jpeg(smooth(10, 10)), *arguments)
    with pytest.raises(ValueError, match="at least 1"):
        decode_reduced(jpeg(smooth(10, 10)), 5, margin=0)


def test_damaged_data_is_an_error():
    with pytest.raises(OSError):
        decode_reduced(b"not an image", 10)
    with pytest.raises(OSError):
        decode_reduced(jpeg(noisy("photo", 300, 200))[:900], 100)
