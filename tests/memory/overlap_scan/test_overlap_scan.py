import gzip
import io
import random
import zlib

import pytest

from velopt.memory.overlap_scan import ScanError, ScanLimit, baseline, contains_marker


def deflate(data):
    engine = zlib.compressobj(wbits=-15)
    return engine.compress(data) + engine.flush()


COMPRESS = {"none": bytes, "zlib": zlib.compress, "gzip": gzip.compress, "deflate": deflate}
KINDS = list(COMPRESS)


@pytest.mark.parametrize("marker", [b"M", b"MA", b"MARKER", b"aab", b"aaaa"])
def test_a_marker_is_found_across_every_border(marker):
    data = b"xxaaxMARKEx" + marker + b"yyy"
    for cut in range(len(data) + 1):
        assert contains_marker([data[:cut], data[cut:]], marker)
        for second in range(cut, len(data) + 1):
            assert contains_marker([data[:cut], data[cut:second], data[second:]], marker)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("block", [1, 2, 3, 5, 7, 64])
def test_blocks_of_any_size_find_it_in_every_format(kind, block):
    for offset in range(12):
        data = b"-" * offset + b"NEEDLE" + b"-" * 20
        packed = COMPRESS[kind](data)
        options = {"compression": kind, "block_size": block}
        assert contains_marker(io.BytesIO(packed), b"NEEDLE", **options)
        assert not contains_marker(io.BytesIO(packed), b"NEEDLES", **options)


@pytest.mark.parametrize("kind", KINDS)
def test_random_data_gives_what_searching_it_whole_gives(kind):
    pick = random.Random(kind)
    answers = set()
    for _ in range(150):
        data = bytes(pick.choices(b"ab", k=pick.randrange(1, 60)))
        marker = bytes(pick.choices(b"ab", k=pick.randrange(1, 9)))
        packed = COMPRESS[kind](data)
        blocks = pick.randrange(1, 12)
        found = contains_marker(io.BytesIO(packed), marker, compression=kind, block_size=blocks)
        assert found == (marker in data)
        assert found == baseline.contains_marker(io.BytesIO(packed), marker, compression=kind)
        answers.add(found)
    assert answers == {True, False}


def test_the_halves_of_a_marker_that_do_not_touch_are_no_marker():
    assert not contains_marker([b"MAR", b"-", b"KER"], b"MARKER")
    assert not contains_marker([b"xMAR", b"", b"-KER"], b"MARKER")
    assert contains_marker([b"MAR", b"", b"KER"], b"MARKER")


def test_highly_compressed_data_is_searched_to_its_end():
    data = bytes(3_000_000) + b"END"
    for kind in ("zlib", "gzip", "deflate"):
        packed = COMPRESS[kind](data)
        assert contains_marker(io.BytesIO(packed), b"END", compression=kind, block_size=4096)
        assert not contains_marker(io.BytesIO(packed), b"ENDE", compression=kind)


@pytest.mark.parametrize("block", [1, 10, 1 << 16])
def test_several_gzip_streams_are_one(block):
    packed = gzip.compress(b"first NEE") + bytes(20) + gzip.compress(b"DLE last") + bytes(8)
    for marker, expected in ((b"NEEDLE", True), (b"last", True), (b"absent", False)):
        found = contains_marker(io.BytesIO(packed), marker, compression="gzip", block_size=block)
        assert (
            found
            == expected
            == baseline.contains_marker(io.BytesIO(packed), marker, compression="gzip")
        )


@pytest.mark.parametrize("kind", ["zlib", "gzip", "deflate"])
@pytest.mark.parametrize("block", [1, 50, 1 << 16])
def test_cut_data_is_never_called_free_of_the_marker(kind, block):
    packed = COMPRESS[kind](random.Random(1).randbytes(200) + b"END")
    first = 1 if kind == "gzip" else 0  # an empty file is a valid gzip file
    for cut in range(first, len(packed), 7):
        with pytest.raises(ScanError, match="ends early"):
            contains_marker(io.BytesIO(packed[:cut]), b"absent", compression=kind, block_size=block)


@pytest.mark.parametrize("kind", ["zlib", "gzip"])
def test_damaged_data_is_reported(kind):
    packed = bytearray(COMPRESS[kind](random.Random(1).randbytes(500)))
    packed[-6] ^= 1  # in the checksum
    for data in (bytes(packed), b"this was never compressed"):
        for scan in (contains_marker, baseline.contains_marker):
            with pytest.raises(ScanError):
                scan(io.BytesIO(data), b"absent", compression=kind)


def test_rubbish_after_a_gzip_stream_is_reported():
    with pytest.raises(ScanError):
        contains_marker([gzip.compress(b"data"), b"rubbish"], b"absent", compression="gzip")


def test_a_bomb_stops_at_the_limit_with_little_read():
    source = io.BytesIO(gzip.compress(bytes(20_000_000)))
    with pytest.raises(ScanLimit, match="100000 bytes"):
        contains_marker(source, b"x", compression="gzip", block_size=1000, max_output=100_000)
    assert source.tell() < len(source.getvalue())


@pytest.mark.parametrize("block", [1, 3, 10, 100])
def test_the_limit_is_exact(block):
    data = b"0123456789"

    def scan(marker, limit):
        return contains_marker(io.BytesIO(data), marker, block_size=block, max_output=limit)

    assert scan(b"789", 10) and not scan(b"x", 10)
    assert scan(b"678", 9)
    for marker, limit in ((b"789", 9), (b"x", 9), (b"0", 0)):
        with pytest.raises(ScanLimit):
            scan(marker, limit)


def test_it_reads_no_further_than_the_marker():
    source = io.BytesIO(b"MARKER" + bytes(1_000_000))
    assert contains_marker(source, b"MARKER", block_size=1000)
    assert source.tell() == 1000 and not source.closed

    def blocks():
        yield b"MARK"
        yield b"ER"
        raise AssertionError("read too far")

    assert contains_marker(blocks(), b"MARKER")


def test_nothing_contains_nothing():
    assert not contains_marker(io.BytesIO(), b"x") and not contains_marker([], b"x")
    assert not contains_marker([], b"x", compression="gzip")
    assert not contains_marker([gzip.compress(b"")], b"x", compression="gzip", max_output=0)


@pytest.mark.parametrize(
    ("marker", "options"),
    [
        (b"", {}),
        (b"x", {"compression": "zip"}),
        (b"x", {"block_size": 0}),
        (b"x", {"max_output": -1}),
    ],
)
def test_wrong_arguments_are_refused(marker, options):
    with pytest.raises(ValueError):
        contains_marker([b"x"], marker, **options)
