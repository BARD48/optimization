import io
import random
import struct
import threading
import zlib

import pytest

from velopt.bench.data import raw_image
from velopt.imaging.direct_png import optimized as reference
from velopt.native.direct_png import PngError, encode_png_native, optimized
from velopt.native.direct_png.benchmark import pixels_of
from velopt.native.direct_png.optimized import MODES


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
    elif optimized._native is None:
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def chunks(data):
    """Walk the file as the standard describes it, checking every length and checksum."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, found = 8, []
    while at < len(data):
        (length,) = struct.unpack(">I", data[at : at + 4])
        kind, body = data[at + 4 : at + 8], data[at + 8 : at + 8 + length]
        checksum = data[at + 8 + length : at + 12 + length]
        assert struct.unpack(">I", checksum)[0] == zlib.crc32(kind + body)
        found.append((kind, body))
        at += 12 + length
    assert at == len(data)
    return found


def decode(data, row_filter="none"):
    parts = chunks(data)
    assert parts[0][0] == b"IHDR" and parts[-1] == (b"IEND", b"")
    assert {kind for kind, _ in parts[1:-1]} == {b"IDAT"}
    width, height, depth, colour, *rest = struct.unpack(">IIBBBBB", parts[0][1])
    assert depth == 8 and rest == [0, 0, 0]
    mode, channels = next((m, c) for m, (c, kind) in MODES.items() if kind == colour)
    raw = zlib.decompress(b"".join(body for kind, body in parts if kind == b"IDAT"))
    row = width * channels
    assert len(raw) == height * (row + 1)
    assert set(raw[:: row + 1]) == {{"none": 0, "up": 2}[row_filter]}
    return width, height, mode, pixels_of(data)[1]


@pytest.mark.parametrize("row_filter", ["none", "up"])
@pytest.mark.parametrize("mode", list(MODES))
@pytest.mark.parametrize(("width", "height"), [(1, 1), (1, 9), (7, 1), (13, 11), (64, 33)])
def test_every_pixel_comes_back(mode, width, height, row_filter):
    size = width * height * MODES[mode][0]
    pixels = random.Random(size).randbytes(size)
    for level in (-1, 0, 1, 6, 9):
        data = encode_png_native(pixels, width, height, mode, row_filter=row_filter, level=level)
        assert decode(data, row_filter) == (width, height, mode, pixels)


@pytest.mark.parametrize("row_filter", ["none", "up"])
@pytest.mark.parametrize("mode", list(MODES))
def test_a_library_that_did_not_write_it_reads_the_same(mode, row_filter):
    image = pytest.importorskip("PIL.Image")
    page = raw_image("photo", 61, 47, mode, padding=5)
    options = {"stride": page.stride, "row_filter": row_filter}
    data = encode_png_native(page.pixels, 61, 47, mode, **options)
    with image.open(io.BytesIO(data)) as opened:
        assert opened.format == "PNG" and opened.size == (61, 47) and opened.mode == mode
        expected = image.frombytes(mode, (61, 47), page.pixels, "raw", mode, page.stride)
        assert opened.tobytes() == expected.tobytes()
    assert pixels_of(data) == pixels_of(reference.encode_png(page.pixels, 61, 47, mode, **options))


def test_padding_is_left_out_and_the_last_row_may_lack_it():
    padded = b"abc\xee\xeedef\xee\xeeghi\xee\xee"
    for pixels in (padded, padded[:-1], padded[:-2]):
        assert decode(encode_png_native(pixels, 3, 3, "L", stride=5))[3] == b"abcdefghi"
    assert decode(encode_png_native(b"abc", 3, 1, "L", stride=10**30))[3] == b"abc"


def test_other_buffers_give_the_same_file():
    pixels = random.Random(3).randbytes(12 * 10 * 3)
    expected = encode_png_native(pixels, 12, 10)
    for given in (
        bytearray(pixels),
        memoryview(pixels),
        memoryview(bytearray(pixels)),
        memoryview(b"xy" + pixels + b"z")[2:-1],
        memoryview(pixels).cast("I"),
        memoryview(pixels).cast("B", (10, 36)),
    ):
        assert encode_png_native(given, 12, 10) == expected


def test_a_writable_buffer_is_free_again_and_was_not_changed():
    pixels = bytearray(random.Random(4).randbytes(300))
    before = bytes(pixels)
    encode_png_native(pixels, 10, 10, row_filter="up")
    assert pixels == before
    pixels.append(0)  # raises BufferError while a view is held


def test_a_long_stream_is_cut_into_several_chunks():
    pixels = random.Random(5).randbytes(1000 * 700)
    data = encode_png_native(pixels, 1000, 700, "L")
    assert sum(kind == b"IDAT" for kind, _ in chunks(data)) > 1
    assert decode(data)[3] == pixels


def test_the_up_filter_helps_where_rows_resemble_each_other():
    smooth = bytes((x + y) // 2 for y in range(200) for x in range(200))
    plain, up = (encode_png_native(smooth, 200, 200, "L", row_filter=f) for f in ("none", "up"))
    assert len(up) < len(plain)


@pytest.mark.parametrize(
    ("arguments", "options"),
    [
        ((b"\0" * 11, 2, 2, "RGB"), {}),
        ((b"\0" * 13, 2, 2, "RGB"), {}),
        ((b"", 0, 2, "L"), {}),
        ((b"", 2, -1, "L"), {}),
        ((b"\0", 2**31, 1, "L"), {}),
        ((b"\0" * 4, 2, 2, "L"), {"stride": 1}),
        ((b"\0" * 4, 2, 2, "P"), {}),
        ((b"\0" * 4, 2, 2, "L"), {"level": 10}),
        ((b"\0" * 4, 2, 2, "L"), {"level": -2}),
        ((b"\0" * 4, 2, 2, "L"), {"row_filter": "paeth"}),
        ((b"\0" * 4, 2, 2, "L"), {"max_pixels": 3}),
        ((b"", 2**31 - 1, 2**31 - 1, "RGBA"), {}),
        ((memoryview(b"\0" * 8)[::2], 2, 2, "L"), {}),
        (("text", 2, 2, "L"), {}),
    ],
)
def test_wrong_descriptions_raise_the_errors_of_the_python_encoder(arguments, options):
    with pytest.raises(PngError) as caught:
        encode_png_native(*arguments, **options)
    with pytest.raises(reference.PngError) as usual:
        reference.encode_png(*arguments, **options)
    assert str(caught.value) == str(usual.value)


def test_threads_encode_at_the_same_time():
    pages = [raw_image("scan", 80 + n, 60, "RGB") for n in range(6)]
    results = [None] * len(pages)
    barrier = threading.Barrier(len(pages), timeout=10)

    def work(place):
        page = pages[place]
        barrier.wait()
        results[place] = encode_png_native(page.pixels, page.width, page.height, page.mode)

    threads = [threading.Thread(target=work, args=(n,), daemon=True) for n in range(len(pages))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    for page, data in zip(pages, results, strict=True):
        assert decode(data)[3] == page.pixels


def test_the_extension_answers_by_itself(route, monkeypatch):
    if route == "python":
        pytest.skip("about the extension")
    monkeypatch.setattr(optimized, "_data", None)
    assert decode(encode_png_native(b"\1\2\3", 1, 1))[3] == b"\1\2\3"
