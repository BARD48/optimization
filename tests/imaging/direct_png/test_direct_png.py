import io
import random
import struct
import zlib

import pytest

from velopt.bench.data import raw_image
from velopt.imaging.direct_png import PngError, encode_png
from velopt.imaging.direct_png.optimized import MODES


def chunks(data):
    """Walk the file as the standard describes it, checking every length and checksum."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, found = 8, []
    while at < len(data):
        (length,) = struct.unpack(">I", data[at : at + 4])
        kind, body = data[at + 4 : at + 8], data[at + 8 : at + 8 + length]
        assert struct.unpack(">I", data[at + 8 + length : at + 12 + length])[0] == zlib.crc32(
            kind + body
        )
        found.append((kind, body))
        at += 12 + length
    assert at == len(data)
    return found


def decode(data):
    """A second, independent reader for the two filters this encoder writes."""
    parts = chunks(data)
    assert parts[0][0] == b"IHDR" and parts[-1] == (b"IEND", b"")
    assert {kind for kind, _ in parts[1:-1]} == {b"IDAT"}
    width, height, depth, colour, *rest = struct.unpack(">IIBBBBB", parts[0][1])
    assert depth == 8 and rest == [0, 0, 0]
    mode, channels = next((m, c) for m, (c, kind) in MODES.items() if kind == colour)
    raw = zlib.decompress(b"".join(body for kind, body in parts if kind == b"IDAT"))
    row = width * channels
    assert len(raw) == height * (row + 1)
    above, out = bytes(row), bytearray()
    for y in range(height):
        kind, line = raw[y * (row + 1)], raw[y * (row + 1) + 1 : (y + 1) * (row + 1)]
        assert kind in (0, 2)
        if kind == 2:
            line = bytes((a + b) & 255 for a, b in zip(line, above, strict=True))
        out += line
        above = line
    return width, height, mode, bytes(out)


@pytest.mark.parametrize("row_filter", ["none", "up"])
@pytest.mark.parametrize("mode", list(MODES))
@pytest.mark.parametrize(("width", "height"), [(1, 1), (1, 9), (7, 1), (13, 11), (64, 33)])
def test_every_pixel_comes_back(mode, width, height, row_filter):
    size = width * height * MODES[mode][0]
    pixels = random.Random(size).randbytes(size)
    data = encode_png(pixels, width, height, mode, row_filter=row_filter)
    assert decode(data) == (width, height, mode, pixels)


@pytest.mark.parametrize("row_filter", ["none", "up"])
@pytest.mark.parametrize("mode", list(MODES))
def test_a_library_that_did_not_write_it_reads_the_same(mode, row_filter):
    image = pytest.importorskip("PIL.Image")
    page = raw_image("photo", 61, 47, mode, padding=5)
    data = encode_png(page.pixels, 61, 47, mode, stride=page.stride, row_filter=row_filter)
    with image.open(io.BytesIO(data)) as opened:
        assert opened.format == "PNG" and opened.size == (61, 47) and opened.mode == mode
        expected = image.frombytes(mode, (61, 47), page.pixels, "raw", mode, page.stride)
        assert opened.tobytes() == expected.tobytes()


def test_alpha_is_kept_exactly():
    pixels = bytes([10, 20, 30, 0, 10, 20, 30, 1, 10, 20, 30, 254, 10, 20, 30, 255])
    assert decode(encode_png(pixels, 2, 2, "RGBA"))[3] == pixels


def test_padding_is_left_out_and_the_last_row_may_lack_it():
    rows = [b"abc", b"def", b"ghi"]
    padded = b"".join(row + b"\xee\xee" for row in rows)
    for pixels in (padded, padded[:-2]):
        assert decode(encode_png(pixels, 3, 3, "L", stride=5))[3] == b"abcdefghi"


def test_other_buffers_give_the_same_file():
    pixels = random.Random(3).randbytes(12 * 10 * 3)
    expected = encode_png(pixels, 12, 10)
    assert encode_png(bytearray(pixels), 12, 10) == expected
    assert encode_png(memoryview(pixels), 12, 10) == expected


def test_a_long_stream_is_cut_into_several_chunks():
    pixels = random.Random(5).randbytes(1000 * 700)
    data = encode_png(pixels, 1000, 700, "L", level=1)
    assert sum(kind == b"IDAT" for kind, _ in chunks(data)) > 1
    assert decode(data)[3] == pixels


def test_the_up_filter_helps_where_rows_resemble_each_other():
    page = raw_image("photo", 200, 200, "L")
    smooth = bytes((x + y) // 2 for y in range(200) for x in range(200))
    plain, up = (encode_png(smooth, 200, 200, "L", row_filter=f) for f in ("none", "up"))
    assert len(up) < len(plain)
    assert decode(encode_png(page.pixels, 200, 200, "L", row_filter="up"))[3] == page.pixels


@pytest.mark.parametrize(
    ("arguments", "options", "reason"),
    [
        ((b"\0" * 11, 2, 2, "RGB"), {}, "expected 12"),
        ((b"\0" * 13, 2, 2, "RGB"), {}, "expected 12"),
        ((b"", 0, 2, "L"), {}, "cannot be"),
        ((b"", 2, -1, "L"), {}, "cannot be"),
        ((b"\0", 2**31, 1, "L"), {}, "cannot be"),
        ((b"\0" * 4, 2, 2, "L"), {"stride": 1}, "stride"),
        ((b"\0" * 4, 2, 2, "P"), {}, "mode"),
        ((b"\0" * 4, 2, 2, "L"), {"level": 10}, "level"),
        ((b"\0" * 4, 2, 2, "L"), {"row_filter": "paeth"}, "row_filter"),
        ((b"\0" * 4, 2, 2, "L"), {"max_pixels": 3}, "max_pixels"),
        ((memoryview(b"\0" * 8)[::2], 2, 2, "L"), {}, "contiguous"),
    ],
)
def test_a_wrong_description_is_refused(arguments, options, reason):
    with pytest.raises(PngError, match=reason):
        encode_png(*arguments, **options)


def test_a_huge_size_is_refused_before_any_memory_is_taken():
    with pytest.raises(PngError, match="max_pixels"):
        encode_png(b"", 2**31 - 1, 2**31 - 1, "RGBA")
