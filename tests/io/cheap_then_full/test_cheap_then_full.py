import random
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.io.cheap_then_full import Escalated, EscalatingFetcher, site_of
from velopt.io.cheap_then_full.baseline import FullFetcher


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class Web:
    """``cheap`` works except for the addresses in ``hard``; ``full`` except for ``broken``."""

    def __init__(self, hard=(), broken=(), error=None):
        self.hard, self.broken, self.error = set(hard), set(broken), error
        self.calls = []

    def cheap(self, url):
        self.calls.append("cheap")
        if url in self.hard or url in self.broken:
            if self.error:
                raise self.error
            return ""
        return f"text {url}"

    def full(self, url):
        self.calls.append("full")
        return "" if url in self.broken else f"text {url}"

    def fetcher(self, **options):
        return EscalatingFetcher(self.cheap, self.full, lambda url, text: bool(text), **options)

    def visit(self, fetcher, url):
        self.calls.clear()
        result = fetcher.fetch(url)
        return result, "+".join(self.calls)


@pytest.mark.parametrize("error", [None, TimeoutError(), ValueError()])
def test_full_is_called_only_when_cheap_fails(error):
    web = Web(hard={"http://b/1"}, error=error)
    fetcher = web.fetcher()
    assert web.visit(fetcher, "http://a/1") == (Escalated("text http://a/1", True, False), "cheap")
    assert web.visit(fetcher, "http://b/1") == (
        Escalated("text http://b/1", True, True),
        "cheap+full",
    )


def test_a_site_is_learned_after_failures_in_a_row():
    hard = [f"http://b/{n}" for n in range(10)]
    web = Web(hard=hard)
    fetcher = web.fetcher(after_failures=2)
    assert [web.visit(fetcher, url)[1] for url in hard[:2]] == ["cheap+full"] * 2
    assert web.visit(fetcher, hard[2])[1] == "full"
    assert web.visit(fetcher, "http://a/")[1] == "cheap"
    mixed = web.fetcher(after_failures=2)
    order = [hard[0], "http://b/easy", hard[1], "http://b/easy", hard[2], hard[3], "http://b/easy"]
    assert [web.visit(mixed, url)[1] for url in order] == [
        "cheap+full",
        "cheap",
        "cheap+full",
        "cheap",
        "cheap+full",
        "cheap+full",
        "full",
    ]


def test_what_was_learned_expires():
    clock = Clock()
    web = Web(hard={"http://b/"})
    fetcher = web.fetcher(after_failures=1, remember=100, clock=clock)
    web.visit(fetcher, "http://b/")
    clock.now = 99.9
    assert web.visit(fetcher, "http://b/")[1] == "full"
    clock.now = 100
    assert web.visit(fetcher, "http://b/")[1] == "cheap+full"
    web.hard.clear()  # the site was rebuilt
    clock.now = 200
    assert web.visit(fetcher, "http://b/")[1] == "cheap"
    assert web.visit(fetcher, "http://b/")[1] == "cheap"


def test_a_page_that_nobody_completes_teaches_nothing():
    web = Web(broken={"http://a/gone"})
    fetcher = web.fetcher(after_failures=1)
    for _ in range(3):
        result, calls = web.visit(fetcher, "http://a/gone")
        assert result == Escalated("", False, True) and calls == "cheap+full"
    assert web.visit(fetcher, "http://a/")[1] == "cheap"


def test_the_number_of_sites_is_limited():
    web = Web(hard={f"http://s{n}/" for n in range(5)})
    fetcher = web.fetcher(after_failures=1, max_sites=2)
    for n in range(5):
        web.visit(fetcher, f"http://s{n}/")
    assert len(fetcher._sites) == 2
    assert [web.visit(fetcher, f"http://s{n}/")[1] for n in (3, 4, 0)] == [
        "full",
        "full",
        "cheap+full",
    ]


def test_errors_of_full_are_passed_on_and_not_learned():
    def broken(url):
        raise OSError("no browser")

    calls = []
    fetcher = EscalatingFetcher(
        lambda url: calls.append(url) or "", broken, lambda url, text: bool(text), after_failures=1
    )
    for _ in range(2):
        with pytest.raises(OSError):
            fetcher.fetch("http://a/")
    assert len(calls) == 2


def test_sites():
    assert site_of("https://User:Pw@Example.org:8443/x?y") == "example.org:8443"
    assert site_of("http://example.org") == "example.org"
    web = Web(hard={"http://a/app/1", "http://a/app/2"})
    fetcher = web.fetcher(after_failures=1, site=lambda url: url.rpartition("/")[0])
    web.visit(fetcher, "http://a/app/1")
    assert web.visit(fetcher, "http://a/app/2")[1] == "full"
    assert web.visit(fetcher, "http://a/docs/1")[1] == "cheap"


def test_same_content_as_always_using_full():
    pick = random.Random(6)
    urls = [f"http://s{pick.randrange(20)}/{n}" for n in range(500)]
    web = Web(hard={url for url in urls if hash_of(url) % 3 == 0})
    expected = [FullFetcher(web.full, lambda u, t: bool(t)).fetch(url).content for url in urls]
    web.calls.clear()
    fetcher = web.fetcher()
    assert [fetcher.fetch(url).content for url in urls] == expected
    assert web.calls.count("full") < len(urls)


def hash_of(url):
    return sum(url.partition("/")[2].partition("/")[2].partition("/")[0].encode())


def test_threads():
    web = Web(hard={f"http://s{n}/" for n in range(0, 50, 2)})
    fetcher = web.fetcher(after_failures=1, max_sites=10)
    urls = [f"http://s{n % 50}/" for n in range(2000)]
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(fetcher.fetch, urls))
    assert [result.content for result in results] == [f"text {url}" for url in urls]
    assert len(fetcher._sites) <= 10


@pytest.mark.parametrize("options", [{"after_failures": 0}, {"remember": -1}, {"max_sites": 0}])
def test_wrong_options(options):
    with pytest.raises(ValueError):
        Web().fetcher(**options)
