import io
import random
import struct

import pytest

Image = pytest.importorskip("PIL.Image")

from velopt.imaging.check_before_decode import (  # noqa: E402
    ImageHeaderError,
    ImageInfo,
    ImageTooLarge,
    baseline,
    check_image,
    image_size,
)
from velopt.imaging.check_before_decode.example import announced  # noqa: E402

SIZES = [(1, 1), (1, 300), (257, 1), (64, 48), (513, 77)]


def encoded(size, kind, mode="RGB", **options):
    output = io.BytesIO()
    noise = random.Random(str(size)).randbytes(size[0] * size[1] * 3)
    Image.frombytes("RGB", size, noise).convert(mode).save(output, kind, **options)
    return output.getvalue()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize(
    ("kind", "options"),
    [
        ("PNG", {}),
        ("PNG", {"mode": "P"}),
        ("PNG", {"mode": "L"}),
        ("GIF", {"mode": "L"}),
        ("GIF", {"mode": "L", "interlace": 0, "comment": b"made here"}),
        ("JPEG", {}),
        ("JPEG", {"mode": "L"}),
        ("JPEG", {"mode": "CMYK"}),
        ("JPEG", {"progressive": True, "optimize": True}),
        ("JPEG", {"comment": b"words" * 200, "icc_profile": b"p" * 70_000, "dpi": (72, 72)}),
    ],
)
def test_the_library_reads_the_same_size(size, kind, options):
    data = encoded(size, kind, **options)
    assert image_size(data) == ImageInfo(kind, *size)
    assert image_size(data) == baseline.check_image(data, max_pixels=10**9)
    assert image_size(bytearray(data)) == image_size(memoryview(data)) == image_size(data)


def segment(marker, body):
    return bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body


def frame(width, height, marker=0xC0):
    return segment(marker, struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00")


def test_a_preview_inside_the_metadata_is_not_the_image():
    preview = encoded((16, 16), "JPEG")
    whole = encoded((200, 100), "JPEG")
    data = whole[:2] + segment(0xE1, b"Exif\0\0" + preview) + whole[2:]
    assert image_size(data) == ImageInfo("JPEG", 200, 100)
    assert baseline.check_opened(data, max_pixels=10**9) == image_size(data)


def test_fill_bytes_and_lone_markers_are_skipped():
    start = b"\xff\xd8\xff\xff\xff\xe0" + struct.pack(">H", 4) + b"ab" + b"\xff\x01\xff\xd3"
    assert image_size(start + frame(30, 20, 0xC2) + b"\xff\xda") == ImageInfo("JPEG", 30, 20)


@pytest.mark.parametrize(
    ("rest", "reason"),
    [
        (b"", "marker"),
        (b"\xe0", "segment"),
        (b"\xe0\x00\x01", "wrong length"),
        (b"\xe0\x00\x09ab", "cut off"),
        (b"\xd9", "misplaced"),
        (b"\xe0\x00\x02ab", "no marker"),
        (frame(9, 9)[1:], "before its pixel data"),
        (segment(0xC0, b"\x08\x00\x09\x00")[1:], "too short"),
        (frame(9, 9)[1:] + frame(9999, 9999) + b"\xff\xda", "twice"),
        (segment(0xC4, b"\x08\x00\x09\x00\x09\x01")[1:] + b"\xff\xda", "without a frame"),
        (frame(9, 0)[1:] + b"\xff\xda", "9 x 0"),
    ],
)
def test_a_damaged_jpeg_header_is_refused(rest, reason):
    with pytest.raises(ImageHeaderError, match=reason):
        image_size(b"\xff\xd8\xff" + rest)


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "GIF"])
def test_a_header_cut_off_anywhere_is_refused(kind):
    data = encoded((40, 30), kind)
    complete = {
        "PNG": 33,
        "JPEG": data.find(b"\xff\xda") + 2,
        "GIF": data.find(b"\x2c", 13 + 3 * 2 ** ((data[10] & 7) + 1)) + 10,
    }[kind]
    for end in range(complete):
        with pytest.raises(ImageHeaderError):
            image_size(data[:end])
    assert image_size(data[:complete]) == ImageInfo(kind, 40, 30)


def test_a_png_header_with_a_flipped_bit_is_refused():
    data = encoded((40, 30), "PNG")
    for at in range(8, 33):
        broken = bytearray(data)
        broken[at] ^= 4
        with pytest.raises(ImageHeaderError):
            image_size(broken)
    for size in ((0, 5), (5, 0), (2**31, 1)):
        with pytest.raises(ImageHeaderError, match="announces"):
            image_size(announced(*size))


def gif(canvas, *frames):
    out = b"GIF89a" + struct.pack("<HH", *canvas) + b"\x80\0\0" + bytes(6)
    out += b"\x21\xfe\x03abc\0"
    for left, top, width, height in frames:
        out += b"\x2c" + struct.pack("<HHHH", left, top, width, height) + b"\0"
        out += b"\x02\x02\x44\x01\0"
    return out + b";"


def test_a_gif_frame_beyond_the_canvas_counts():
    assert image_size(gif((1, 1), (0, 0, 1, 1))) == ImageInfo("GIF", 1, 1)
    trick = gif((1, 1), (0, 0, 1, 1), (100, 0, 60_000, 50_000))
    assert image_size(trick) == ImageInfo("GIF", 60_100, 50_000)
    with pytest.raises(ImageTooLarge):
        check_image(trick, max_pixels=50_000_000)


def test_a_gif_without_a_frame_or_with_an_unknown_block_is_refused():
    with pytest.raises(ImageHeaderError, match="first frame"):
        image_size(gif((5, 5)))
    with pytest.raises(ImageHeaderError, match="unknown block"):
        image_size(gif((5, 5))[:-1] + b"\x99")


def test_an_animation_agrees_with_the_library():
    frames = [Image.new("P", (30, 20), colour) for colour in (1, 2, 3)]
    output = io.BytesIO()
    frames[0].save(output, "GIF", save_all=True, append_images=frames[1:], duration=10)
    assert image_size(output.getvalue()) == ImageInfo("GIF", 30, 20)


def test_limits_are_exact():
    data = announced(200, 50)
    assert check_image(data, max_pixels=10_000, max_side=200).pixels == 10_000
    with pytest.raises(ImageTooLarge, match="9999 pixels"):
        check_image(data, max_pixels=9_999)
    with pytest.raises(ImageTooLarge, match="side above 199"):
        check_image(data, max_pixels=10_000, max_side=199)
    for wrong in ({"max_pixels": 0}, {"max_pixels": 1, "max_side": 0}):
        with pytest.raises(ValueError, match="at least 1"):
            check_image(data, **wrong)


def test_all_checks_give_the_same_verdict():
    data = encoded((60, 60), "PNG")
    for check in (baseline.check_image, baseline.check_opened, check_image):
        assert check(data, max_pixels=3600) == ImageInfo("PNG", 60, 60)
        with pytest.raises(ImageTooLarge):
            check(data, max_pixels=3599)


@pytest.mark.parametrize("data", [b"", b"GIF", b"BM" + bytes(60), b"RIFF" + bytes(60)])
def test_other_formats_are_refused(data):
    with pytest.raises(ImageHeaderError, match="not a PNG"):
        image_size(data)


def test_random_bytes_behind_a_signature_never_raise_anything_else():
    draw = random.Random(11)
    for start in (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF89a"):
        for _ in range(2000):
            try:
                info = image_size(start + draw.randbytes(draw.randrange(80)))
            except ImageHeaderError:
                continue
            assert info.pixels > 0
