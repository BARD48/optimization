import json
import random
from array import array
from dataclasses import dataclass, field, replace

import pytest

from velopt.bench.servers import LocalServer, ask
from velopt.io.negotiate_compact import AnswerForm, WrongAnswer, fetch_compact
from velopt.io.negotiate_compact.baseline import fetch_plain
from velopt.io.negotiate_compact.benchmark import SUITE, forms, make_producer

COMPACT = AnswerForm("application/x-int; bytes=2", lambda b: int.from_bytes(b, "big"), size=2)
PLAIN = AnswerForm("text/plain", lambda b: int(b.decode()))


@dataclass
class Reply:
    body: bytes = b""
    kind: str = ""
    status: int = 200
    more: dict = field(default_factory=dict)

    @property
    def headers(self):
        return {**({"content-TYPE": self.kind} if self.kind else {}), **self.more}


GOOD = Reply(b"\x01\x00", "application/x-int; bytes=2")
TEXT = Reply(b"256", "text/plain; charset=utf-8")


def fetch(*replies, compact=COMPACT, plain=PLAIN):
    """Give the replies one after another; returns the result and what was asked for."""
    asked, waiting = [], list(replies)

    def send(accept):
        asked.append(accept)
        return waiting.pop(0)

    result = fetch_compact(send, compact, plain)
    assert not waiting
    return result, asked


def test_an_honoured_wish_is_decoded_directly():
    result, asked = fetch(GOOD)
    assert (result.value, result.compact, result.received, result.requests) == (256, True, 2, 1)
    assert asked == ["application/x-int; bytes=2, text/plain;q=0.5"]


def test_an_ignored_wish_is_converted_without_a_second_request():
    result, _ = fetch(TEXT)
    assert (result.value, result.compact, result.received, result.requests) == (256, False, 3, 1)


@pytest.mark.parametrize(
    "wrong",
    [
        Reply(b"\x01", GOOD.kind),  # too short
        Reply(b"\x01\x00\x00", GOOD.kind),  # too long: not the size that was asked for
        Reply(b"", GOOD.kind),
        Reply(b"\x01\x00", GOOD.kind, more={"Content-Length": "4"}),  # cut on the way
        Reply(b"\x01\x00", "application/x-int; bytes=4"),  # another size
        Reply(b"\x01\x00", "application/x-int"),  # does not say which
        Reply(b"\x01\x00", "application/octet-stream"),
        Reply(b"\x01\x00"),  # says nothing
        Reply(b"<html>", "text/html"),
        Reply(b"no", "text/html", 406),
        Reply(b"no", "text/plain", 415),
    ],
)
def test_a_wrong_answer_is_asked_for_again_in_the_plain_form(wrong):
    result, asked = fetch(wrong, TEXT)
    assert (result.value, result.compact, result.requests) == (256, False, 2)
    assert result.received == len(wrong.body) + 3
    assert asked[1] == "text/plain"


def test_a_compact_body_that_cannot_be_decoded_is_not_used():
    compact = AnswerForm("application/json", json.loads)
    result, _ = fetch(Reply(b"{", "application/json"), TEXT, compact=compact)
    assert result.value == 256 and not result.compact


@pytest.mark.parametrize(
    ("reply", "kind"),
    [
        (GOOD, "Application/X-Int;Bytes=2; v=1"),
        (GOOD, 'application/x-int; bytes="2"'),
    ],
)
def test_the_type_is_compared_as_the_standard_says(reply, kind):
    assert fetch(replace(reply, kind=kind))[0].compact


def test_a_compressed_transfer_declares_another_length():
    more = {"Content-Length": "22", "Content-Encoding": "gzip"}
    assert fetch(replace(GOOD, more=more))[0].compact


@pytest.mark.parametrize(
    "replies",
    [
        [Reply(b"", "text/plain", 500)],
        [Reply(b"", "text/plain", 404)],
        [Reply(b"", "text/html"), Reply(b"", "text/html")],
        [Reply(b"x", GOOD.kind), Reply(b"x", GOOD.kind)],
        [Reply(b"x", GOOD.kind), Reply(b"256", "text/plain", 503)],
        [Reply(b"256", "text/plain", more={"Content-Length": "5"})],
    ],
)
def test_without_a_right_answer_there_is_an_error(replies):
    with pytest.raises(WrongAnswer):
        fetch(*replies)


def test_the_size_of_the_plain_form_is_checked_too():
    with pytest.raises(WrongAnswer, match="expected 4"):
        fetch(TEXT, plain=replace(PLAIN, size=4))


def test_errors_of_the_request_and_of_the_plain_form_are_passed_on():
    def send(accept):
        raise ConnectionError("no route")

    with pytest.raises(ConnectionError, match="no route"):
        fetch_compact(send, COMPACT, PLAIN)
    with pytest.raises(ValueError, match="invalid literal"):
        fetch(Reply(b"many", "text/plain"))


@pytest.mark.parametrize("seed", range(4))
def test_both_ways_give_the_same_floats_to_the_last_bit(seed):
    """Rounding decimal text to 32 bits must equal what the producer rounded itself."""
    pick = random.Random(seed)
    values = [pick.uniform(-1, 1) * 10.0 ** pick.randint(-44, 38) for _ in range(400)]
    values += [0.0, -0.0, 1e-46, 2**-149, 1 + 2**-24, 1 + 2**-23, 0.1]
    packed = array("f", values).tobytes()
    if array("H", [1]).tobytes() != b"\x01\x00":
        pytest.skip("the compact form of this test is little-endian")
    compact, plain = forms(1, len(values))
    assert compact.decode(packed) == plain.decode(json.dumps([values]).encode())


def test_against_a_real_server():
    producer = make_producer(5, 8)
    with LocalServer(producer.answer) as server:

        def send(accept):
            return ask(server.url(), headers={"Accept": accept})

        usual = fetch_plain(send, forms(5, 8)[1])
        server.reset()
        asked = fetch_compact(send, *forms(5, 8))
    assert asked.value == usual.value and len(asked.value) == 5
    assert asked.compact and asked.received == 5 * 8 * 4 < usual.received


def test_no_loss_against_a_producer_that_ignores_the_wish():
    results = []
    for variant in SUITE.variants:
        prepared = variant.setup(make_producer(3, 4))
        try:
            results.append(variant.run(prepared))
        finally:
            variant.teardown(prepared)
    usual, compact, ignored = results
    assert usual.value == compact.value == ignored.value
    assert ignored.received == usual.received and ignored.requests == 1
