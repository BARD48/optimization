import random
import threading

import pytest

from velopt.bench.servers import Answer, LocalServer, ask
from velopt.io.conditional_fetch import ConditionalFetcher, Fetched, FetchError
from velopt.io.conditional_fetch.baseline import PlainFetcher
from velopt.io.conditional_fetch.benchmark import ROUNDS, Site


class Origin:
    """A server as a function. Answers 304 as the standard says, and records what was asked."""

    def __init__(self, body=b"one", etag=None, modified=None, **headers):
        self.body, self.etag, self.modified = body, etag, modified
        self.headers = {name.replace("_", "-"): value for name, value in headers.items()}
        self.asked = []

    def __call__(self, url, headers):
        self.asked.append(dict(headers))
        own = {"ETAG": self.etag, "last-modified": self.modified, **self.headers}
        own = {name: value for name, value in own.items() if value}
        if "If-None-Match" in headers:
            same = headers["If-None-Match"].removeprefix("W/") == (self.etag or "").removeprefix(
                "W/"
            )
        else:
            same = "If-Modified-Since" in headers and headers["If-Modified-Since"] == self.modified
        return Answer(304, own, b"") if same else Answer(200, own, self.body)


@pytest.mark.parametrize(
    ("validators", "condition"),
    [
        ({"etag": '"a"'}, {"If-None-Match": '"a"'}),
        ({"etag": 'W/"a"'}, {"If-None-Match": 'W/"a"'}),
        ({"modified": "yesterday"}, {"If-Modified-Since": "yesterday"}),
        (
            {"etag": '"a"', "modified": "yesterday"},
            {"If-None-Match": '"a"', "If-Modified-Since": "yesterday"},
        ),
    ],
)
def test_an_unchanged_page_does_not_travel(validators, condition):
    origin = Origin(**validators)
    fetcher = ConditionalFetcher(origin)
    assert fetcher.fetch("u") == Fetched(b"one", True, 3)
    assert fetcher.fetch("u") == fetcher.fetch("u") == Fetched(b"one", False, 0)
    assert origin.asked == [{}, condition, condition]


def test_a_changed_page_travels_and_replaces_the_old_one():
    origin = Origin(etag='"a"')
    fetcher = ConditionalFetcher(origin)
    fetcher.fetch("u")
    origin.body, origin.etag = b"two!", '"b"'
    assert fetcher.fetch("u") == Fetched(b"two!", True, 4)
    assert fetcher.fetch("u") == Fetched(b"two!", False, 0)
    origin.etag = '"c"'  # a new tag for the same content
    assert fetcher.fetch("u") == Fetched(b"two!", False, 4)


def test_without_validators_the_digest_decides():
    origin = Origin()
    fetcher = ConditionalFetcher(origin)
    assert [fetcher.fetch("u") for _ in range(2)] == [
        Fetched(b"one", True, 3),
        Fetched(b"one", False, 3),
    ]
    origin.body = b""
    assert fetcher.fetch("u") == Fetched(b"", True, 0)
    assert fetcher.fetch("u") == Fetched(b"", False, 0)
    assert origin.asked == [{}] * 4


def test_lost_content_is_fetched_in_full():
    origin, bodies = Origin(etag='"a"'), {}
    fetcher = ConditionalFetcher(origin, bodies=bodies)
    fetcher.fetch("u")
    bodies.clear()
    assert fetcher.fetch("u") == Fetched(b"one", False, 3)
    assert origin.asked == [{}, {"If-None-Match": '"a"'}, {}]
    assert bodies == {"u": b"one"}
    bodies["u"] = b""  # empty is not missing
    assert fetcher.fetch("u") == Fetched(b"", False, 0)


def test_a_304_about_another_version_is_not_believed():
    answers = [
        Answer(200, {"ETag": '"a"'}, b"one"),
        Answer(304, {"ETag": '"b"'}, b""),
        Answer(200, {"ETag": '"b"'}, b"two"),
        Answer(304, {"ETag": 'W/"b"'}, b""),
    ]
    fetcher = ConditionalFetcher(lambda url, headers: answers.pop(0))
    assert [fetcher.fetch("u").body for _ in range(3)] == [b"one", b"two", b"two"]
    assert not answers


def test_a_304_nobody_asked_for_is_an_error_after_a_second_try():
    calls = []
    fetcher = ConditionalFetcher(lambda url, h: calls.append(h) or Answer(304, {}, b""))
    with pytest.raises(FetchError) as caught:
        fetcher.fetch("u")
    assert caught.value.status == 304 and calls == [{}, {}]


def test_other_statuses_leave_what_is_stored():
    origin = Origin(etag='"a"')
    broken = []
    fetcher = ConditionalFetcher(
        lambda url, headers: Answer(503, {}, b"later") if broken else origin(url, headers)
    )
    fetcher.fetch("u")
    broken.append(True)
    with pytest.raises(FetchError, match="503"):
        fetcher.fetch("u")
    broken.clear()
    assert fetcher.fetch("u") == Fetched(b"one", False, 0)


def test_the_number_of_entries_is_limited():
    origin, bodies = Origin(etag='"a"'), {}
    fetcher = ConditionalFetcher(origin, bodies=bodies, max_entries=2)
    for url in ("a", "b", "a", "c"):  # "a" was used again, so "b" goes
        fetcher.fetch(url)
    assert sorted(bodies) == ["a", "c"]
    assert not fetcher.fetch("a").changed
    assert fetcher.fetch("b").changed
    with pytest.raises(ValueError):
        ConditionalFetcher(origin, max_entries=0)


def test_no_store_is_respected():
    origin, bodies = Origin(etag='"a"', Cache_Control="private, No-Store"), {}
    fetcher = ConditionalFetcher(origin, bodies=bodies)
    for _ in range(2):
        assert fetcher.fetch("u") == Fetched(b"one", True, 3)
    assert bodies == {} and origin.asked == [{}, {}]


def test_a_slow_304_does_not_bring_back_an_older_page():
    origin = Origin(etag='"a"')
    reached, go = threading.Event(), threading.Event()

    def send(url, headers):
        if threading.current_thread() is late:
            answer = origin(url, headers)
            if headers:
                reached.set()
                assert go.wait(5)
            return answer
        return origin(url, headers)

    results = []
    fetcher = ConditionalFetcher(send)
    late = threading.Thread(target=lambda: results.append(fetcher.fetch("u")))
    fetcher.fetch("u")
    late.start()
    assert reached.wait(5)
    origin.body, origin.etag = b"two", '"b"'
    assert fetcher.fetch("u").body == b"two"
    go.set()
    late.join(5)
    assert results == [Fetched(b"two", False, 3)]


def test_same_as_the_baseline_against_a_server():
    site = Site(4, 3000)

    def visit(server, fetcher):
        results = []
        for site.round in range(ROUNDS):
            order = random.Random(site.round).sample(range(site.pages), site.pages)
            for number in order:
                fetched = fetcher.fetch(server.url(f"/{number}"))
                results.append((number, fetched.body, fetched.changed))
        return results

    with LocalServer(site.answer) as server:
        send = lambda url, headers: ask(url, headers=headers)  # noqa: E731
        expected = visit(server, PlainFetcher(send))
        plain = server.sent
        server.reset()
        assert visit(server, ConditionalFetcher(send)) == expected
        assert server.sent < plain * 0.7
        assert any(changed for _, _, changed in expected[site.pages :])
