import random

import pytest

pytest.importorskip("PIL")

from velopt.imaging.channel_order import baseline, swap_red_blue

SIZES = [(1, 1), (1, 5), (5, 1), (7, 3), (16, 16), (33, 9)]


@pytest.mark.parametrize("channels", [3, 4])
@pytest.mark.parametrize(("width", "height"), SIZES)
@pytest.mark.parametrize("padding", [0, 1, 3, 4, 12])
def test_it_does_what_the_loop_does_and_leaves_padding_alone(channels, width, height, padding):
    row = width * channels
    stride = row + padding
    pixels = random.Random(row * height + padding).randbytes(stride * height)
    swapped = swap_red_blue(pixels, width, height, channels, stride=stride)
    assert swapped == baseline.swap_per_pixel(pixels, width, height, channels, stride=stride)
    for start in range(0, len(pixels), stride):
        assert swapped[start + row : start + stride] == pixels[start + row : start + stride]
    without_the_last = pixels[: len(pixels) - padding]
    assert (
        swap_red_blue(without_the_last, width, height, channels, stride=stride)
        == swapped[: len(pixels) - padding]
    )


@pytest.mark.parametrize("channels", [3, 4])
def test_the_library_agrees(channels):
    pixels = random.Random(channels).randbytes(31 * 17 * channels)
    assert swap_red_blue(pixels, 31, 17, channels) == baseline.swap_red_blue(
        pixels, 31, 17, channels
    )


def test_twice_is_the_original_and_alpha_never_moves():
    pixels = random.Random(9).randbytes(13 * 11 * 4)
    once = swap_red_blue(pixels, 13, 11, 4)
    assert once[1::4] == pixels[1::4] and once[3::4] == pixels[3::4]
    assert swap_red_blue(once, 13, 11, 4) == pixels


def test_the_input_is_not_changed_and_any_buffer_will_do():
    pixels = bytearray(range(24))
    expected = swap_red_blue(bytes(pixels), 4, 2)
    assert swap_red_blue(pixels, 4, 2) == swap_red_blue(memoryview(pixels), 4, 2) == expected
    assert pixels == bytearray(range(24))


@pytest.mark.parametrize(
    ("arguments", "options", "reason"),
    [
        ((b"\0" * 12, 2, 2, 2), {}, "channels"),
        ((b"", 0, 1), {}, "cannot be"),
        ((b"", 1, -1), {}, "cannot be"),
        ((b"\0" * 12, 2, 2), {"stride": 5}, "stride"),
        ((b"\0" * 11, 2, 2), {}, "expected 12"),
        ((b"\0" * 13, 2, 2), {}, "expected 12"),
        ((b"\0" * 13, 2, 2), {"stride": 8}, "expected 14 to 16"),
    ],
)
def test_wrong_numbers_are_refused(arguments, options, reason):
    with pytest.raises(ValueError, match=reason):
        swap_red_blue(*arguments, **options)
