import itertools
import random

import pytest

from velopt.io.event_stream import Event, EventStreamParser, EventTooLarge
from velopt.io.event_stream.baseline import ChunkParser

LINES = [
    "\ufeff: a comment",
    "",
    "data: first",
    "",
    "event: price",
    "id: 7",
    "data:12 €",
    "data",
    "data:  two spaces: and a colon",
    "",
    "event: dropped, it has no data",
    "",
    "unknown: field",
    "retry: 2500",
    "data: 😀\u2028ışğ",
    "",
    "id",
    "data:",
    "",
    "data: never finished",
]
EVENTS = [
    Event("first"),
    Event("12 €\n\n two spaces: and a colon", "price", "7"),
    Event("😀\u2028ışğ", "message", "7"),
    Event("", "message", ""),
]


def parse(chunks, **options):
    parser = EventStreamParser(**options)
    return [event for chunk in chunks for event in parser.feed(chunk)]


@pytest.mark.parametrize("end", ["\n", "\r", "\r\n"])
def test_every_way_to_cut_in_two_gives_the_same(end):
    stream = end.join(LINES).encode()
    for cut in range(len(stream) + 1):
        assert parse([stream[:cut], stream[cut:]]) == EVENTS, stream[max(0, cut - 9) : cut]


@pytest.mark.parametrize("end", ["\n", "\r", "\r\n"])
def test_byte_by_byte_and_at_random(end):
    stream = end.join(LINES).encode()
    assert parse(stream[at : at + 1] for at in range(len(stream))) == EVENTS
    pick = random.Random(4)
    for _ in range(50):
        cuts = sorted(pick.choices(range(len(stream) + 1), k=6))
        edges = [0, *cuts, len(stream)]
        assert parse(stream[a:b] for a, b in itertools.pairwise(edges)) == EVENTS


def test_mixed_line_ends():
    assert parse([b"data: a\r\n\r", b"\ndata: b\n\rdata: c\r\r"]) == [
        Event("a"),
        Event("b"),
        Event("c"),
    ]


def test_an_event_comes_with_the_call_that_completes_it():
    parser = EventStreamParser()
    assert parser.feed(b"data: a\r\n") == []
    assert parser.feed(b"\r") == [Event("a")]
    assert parser.feed(b"\n") == []
    assert parser.feed(b"") == []
    assert parser.feed(b"data: b\n\n") == [Event("b")]


@pytest.mark.parametrize(
    ("stream", "expected"),
    [  # the examples of the HTML standard
        (b"data: YHOO\ndata: +2\ndata: 10\n\n", [Event("YHOO\n+2\n10")]),
        (
            b": test\n\ndata: first event\nid: 1\n\ndata:second event\nid\n\ndata:  third\n\n",
            [Event("first event", id="1"), Event("second event"), Event(" third")],
        ),
        (b"data\n\ndata\ndata\n\ndata:", [Event(""), Event("\n")]),
        (b"data:test\n\ndata: test\n\n", [Event("test"), Event("test")]),
    ],
)
def test_the_examples_of_the_standard(stream, expected):
    assert parse([stream]) == expected


def test_ids_and_retry():
    parser = EventStreamParser()
    parser.feed(b"id: 1\nretry: 100\ndata: x\n\n")
    assert (parser.last_id, parser.retry) == ("1", 100)
    parser.feed(b"id: a\0b\nretry: soon\nretry: -5\nretry: \xd9\xa1\n\n")
    assert (parser.last_id, parser.retry) == ("1", 100)
    parser.feed(b"retry: " + b"9" * 5000 + b"\n\nid: 2\n")
    assert (parser.last_id, parser.retry) == ("1", 100)
    assert parser.feed(b"\n") == [] and parser.last_id == "2"
    assert parser.feed(b"data: y\n\n") == [Event("y", id="2")]


def test_broken_letters_do_not_stop_it():
    assert parse([b"data: a\xff", b"b\n\n"]) == [Event("a�b")]


@pytest.mark.parametrize("size", [1, 5, 1000])
def test_the_limit_holds_for_every_cut(size):
    def cut(stream):
        return [stream[at : at + size] for at in range(0, len(stream), size)]

    fits = b"data: 1234\n\n" * 3 + b"data: 12\ndata: 3\n\n"
    assert len(parse(cut(fits), max_characters=10)) == 4
    for stream in (b"data: 12345\n\n", b"data: 123\ndata: 123\n", b":" + b"x" * 50):
        parser = EventStreamParser(max_characters=10)
        events = []
        with pytest.raises(EventTooLarge) as caught:
            for chunk in cut(b"data: ok\n\n" + stream):
                events += parser.feed(chunk)
        assert events + caught.value.events == [Event("ok")]
    with pytest.raises(ValueError):
        EventStreamParser(max_characters=0)


def test_the_usual_way_breaks_where_this_does_not():
    stream = b"data: one\n\ndata: two\n\n"
    assert ChunkParser().feed(stream) == parse([stream])
    broken = [
        cut
        for cut in range(1, len(stream))
        if ChunkParser().feed(stream[:cut]) + ChunkParser().feed(stream[cut:]) != parse([stream])
    ]
    assert len(broken) > len(stream) // 2
