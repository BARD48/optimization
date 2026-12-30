import gzip
import random
import zlib

import pytest

from velopt.io.skip_recompress import RelayError, accepts_encoding, relay_encoded
from velopt.io.skip_recompress.baseline import relay_repacked

TEXT = b"".join(b"line %d of the text\n" % n for n in range(300))


def raw_deflate(data):
    engine = zlib.compressobj(wbits=-15)
    return engine.compress(data) + engine.flush()


def relay(body, coding, client, **headers):
    given = {"Content-Encoding": coding, **{k.replace("_", "-"): v for k, v in headers.items()}}
    return relay_encoded(given, body, client)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("gzip", True),
        ("deflate, GZIP ; q=0.5", True),
        ("x-gzip", True),
        ("br", False),
        ("*", True),
        ("br, *;q=0.1", True),
        ("gzip;q=0", False),
        ("gzip;q=0.000, *", False),
        ("*;q=0", False),
        ("gzip, *;q=0", True),
        ("gzip;q=0.001", True),
        ("identity", False),
        ("gzipped", False),
        ("", False),
        (None, False),
    ],
)
def test_what_a_client_accepts(header, expected):
    assert accepts_encoding(header, "gzip") == accepts_encoding(header, "x-gzip") == expected


def test_the_bytes_pass_untouched_for_a_client_that_accepts_them():
    pieces = [b"not", b"even", b"gzip"]  # it does not look inside
    headers = {"content-encoding": "br", "Content-Length": "11", "ETag": '"1"', "X": "y"}
    relayed = relay_encoded(headers, iter(pieces), "gzip, br")
    assert list(relayed.body) == pieces and not relayed.decoded
    assert relayed.headers == {**headers, "Vary": "Accept-Encoding"}


@pytest.mark.parametrize(
    ("coding", "pack"),
    [
        ("gzip", gzip.compress),
        ("X-GZIP", gzip.compress),
        ("deflate", zlib.compress),
        ("deflate", raw_deflate),
        ("deflate, gzip", lambda data: gzip.compress(zlib.compress(data))),
        ("identity", bytes),
        ("gzip, identity", gzip.compress),
    ],
)
def test_other_clients_get_the_plain_content(coding, pack):
    packed = pack(TEXT)
    for size in (1, 2, 7, 1000, 1 << 20):
        pieces = [packed[at : at + size] for at in range(0, len(packed), size)]
        assert b"".join(relay(pieces, coding, "zstd").body) == TEXT
    assert b"".join(relay(packed, coding, None).body) == TEXT


def test_every_cut_in_two_with_members_and_padding():
    packed = gzip.compress(b"one") + gzip.compress(b"") + gzip.compress(b"two") + bytes(5)
    for cut in range(len(packed) + 1):
        body = relay([packed[:cut], b"", packed[cut:]], "gzip", None).body
        assert b"".join(body) == b"onetwo"


def test_a_body_that_grows_enormously_comes_in_blocks():
    packed = gzip.compress(bytes(20_000_000))
    sizes = [len(piece) for piece in relay([packed], "gzip", None).body]
    assert sum(sizes) == 20_000_000 and max(sizes) <= 1 << 16


@pytest.mark.parametrize("pack", [gzip.compress, zlib.compress, raw_deflate])
def test_a_cut_body_is_an_error(pack):
    packed = pack(TEXT)
    coding = "gzip" if pack is gzip.compress else "deflate"
    for cut in range(1, len(packed), 37):
        with pytest.raises(RelayError):
            list(relay([packed[:cut]], coding, None).body)
    assert list(relay([], coding, None).body) == []  # the answer to HEAD, or an empty one


def test_a_damaged_body_is_an_error():
    pick = random.Random(1)
    packed = bytearray(gzip.compress(TEXT))
    for _ in range(50):
        broken = packed.copy()
        broken[pick.randrange(10, len(packed) - 4)] ^= 0xFF
        with pytest.raises(RelayError):
            list(relay([bytes(broken)], "gzip", None).body)
    with pytest.raises(RelayError, match="damaged"):
        list(relay([b"plain text"], "gzip", None).body)


def test_headers_are_corrected_when_it_unpacks():
    relayed = relay(
        gzip.compress(TEXT),
        "gzip",
        "identity",
        content_length="99",
        Content_MD5="x",
        accept_ranges="bytes",
        Etag='"v1"',
        vary="Cookie",
        Content_Type="text/plain",
    )
    assert relayed.decoded and relayed.headers == {
        "Etag": 'W/"v1"',
        "Content-Type": "text/plain",
        "Vary": "Cookie, Accept-Encoding",
    }
    weak = relay(b"", "gzip", None, ETag='W/"v1"', Vary="*")
    assert weak.headers == {"ETag": 'W/"v1"', "Vary": "*"}
    named = relay(b"", "gzip", "gzip", Vary="accept-encoding")
    assert named.headers["Vary"] == "accept-encoding"


def test_a_body_without_encoding_is_left_alone():
    headers = {"Content-Length": "2"}
    relayed = relay_encoded(headers, [b"ab"], None)
    assert (relayed.headers, list(relayed.body), relayed.decoded) == (headers, [b"ab"], False)


def test_what_cannot_be_unpacked_is_refused_before_it_starts():
    with pytest.raises(RelayError, match="'br'"):
        relay([b"x"], "gzip, br", "gzip")
    with pytest.raises(RelayError, match="range"):
        relay([b"x"], "gzip", None, Content_Range="bytes 0-1/9")
    assert not relay([b"x"], "gzip", "gzip", Content_Range="bytes 0-1/9").decoded


def test_a_decoder_can_be_added():
    def reverse(pieces):
        yield b"".join(pieces)[::-1]

    relayed = relay_encoded(
        {"Content-Encoding": "rev"}, [b"ab", b"c"], None, decoders={"rev": reverse}
    )
    assert b"".join(relayed.body) == b"cba"


@pytest.mark.parametrize("client", ["gzip", "br", None])
def test_same_content_as_repacking(client):
    headers = {"Content-Encoding": "gzip"}
    contents = []
    for relay_one in (relay_encoded, relay_repacked):
        relayed = relay_one(headers, [gzip.compress(TEXT)], client)
        names = {name.lower(): value for name, value in relayed.headers.items()}
        body = b"".join(relayed.body)
        packed = names.get("content-encoding") == "gzip"
        assert packed == (client == "gzip")
        contents.append(gzip.decompress(body) if packed else body)
    assert contents == [TEXT, TEXT]
