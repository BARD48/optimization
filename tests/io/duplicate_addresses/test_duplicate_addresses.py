from urllib.parse import parse_qs, urlsplit

import pytest

from velopt.io.duplicate_addresses import Learned, PatternWatch, canonical, fetch_distinct
from velopt.io.duplicate_addresses.baseline import fetch_all

HOST = "http://h.example"


class Site:
    """Answers with the path and with those parameters that matter."""

    def __init__(self, *matter, only=None):
        self.matter, self.only, self.fetched = matter, only, []

    def content(self, url):
        parts = urlsplit(url)
        query = parse_qs(parts.query, keep_blank_values=True)
        if self.only and not parts.path.endswith(self.only):
            return parts.path.encode()
        return repr((parts.path, [query.get(name) for name in self.matter])).encode()

    def fetch(self, url):
        self.fetched.append(url)
        return self.content(url)

    def crawl(self, urls, watch):
        self.fetched = []
        contents = fetch_distinct(urls, self.fetch, watch)
        return [url for url in urls if contents[url] != self.content(url)]


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("HTTP://H.Example:80#part", "http://h.example/"),
        ("https://h.example:443/A?", "https://h.example/A"),
        ("https://h.example:80/", "https://h.example:80/"),
        ("http://[::80]:80/", "http://[::80]/"),
        ("http://Me:Pw@H.example/x", "http://Me:Pw@h.example/x"),
        ("http://h.example/?b=2&a=1&b=1", "http://h.example/?a=1&b=2&b=1"),
        ("http://h.example/?a+b=%7e%2F&c", "http://h.example/?a+b=~%2F&c="),
        ("http://h.example/a%2Fb/ş?ş=%C5%9F", "http://h.example/a%2Fb/ş?%C5%9F=%C5%9F"),
        ("http://h.example/?a=%FF%fe", "http://h.example/?a=%FF%FE"),
    ],
)
def test_one_form_for_each_address(url, expected):
    assert canonical(url) == expected == canonical(expected)


def test_addresses_that_may_differ_stay_apart():
    several = [
        "/a",
        "/A",
        "/a/",
        "/a?x=1",
        "/a?x=2",
        "/a?X=1",
        "/a?x=1&x=1",
        "/a?x=%FF",
        "/a?x=%FE",
    ]
    assert len({canonical(HOST + each) for each in several}) == len(several)


def test_equal_addresses_are_fetched_once():
    site = Site()
    urls = ["http://h.example/a?x=1&y=2", "http://H.example:80/a?y=2&x=1#top"]
    assert site.crawl(urls, PatternWatch()) == []
    assert site.fetched == urls[:1]


def test_an_idle_parameter_is_left_out_after_enough_contents():
    site, watch = Site("id"), PatternWatch(sample=3)
    urls = [f"{HOST}/item?id={n}&ref={r}" for n in range(10) for r in "abc"]
    assert watch.idle_parameters(urls[0]) == frozenset()
    assert site.crawl(urls, watch) == []
    assert watch.idle_parameters(urls[0]) == {"ref"}
    # Two items are read with all three, the third shows it with its second address.
    assert site.fetched == urls[:8] + urls[9::3]


def test_parameters_that_always_change_together_are_learned_together():
    site, watch = Site("id"), PatternWatch(sample=3)
    urls = [f"{HOST}/item/{n}?ref={r}&visit={n}{r}" for n in range(10) for r in "abc"]
    assert site.crawl(urls, watch) == []
    assert watch.idle_parameters(urls[0]) == {"ref", "visit"}
    assert site.fetched == urls[:8] + urls[9::3]


def test_a_parameter_may_be_absent():
    site, watch = Site(), PatternWatch(sample=3, recheck_every=1000)
    urls = [f"{HOST}/item/{n}{tail}" for n in range(9) for tail in ("", "?ref=a", "?ref=")]
    assert site.crawl(urls, watch) == []
    assert len(site.fetched) == 9 + 2 * 2 + 1


def test_one_content_everywhere_proves_nothing():
    watch = PatternWatch(sample=2)
    for number in range(100):  # a list has only so many pages, all others are empty
        watch.learn(f"{HOST}/list?page={number}", b"nothing here")
    assert watch.idle_parameters(f"{HOST}/list") == frozenset()


def test_a_parameter_that_matters_somewhere_is_kept():
    site, watch = Site("lang", only="/1"), PatternWatch(sample=3)
    urls = [f"{HOST}/page/{n}?lang={code}" for n in range(30) for code in ("de", "en")]
    assert site.crawl(urls[2:4] + urls, watch) == []  # page 1 comes first
    assert watch.idle_parameters(urls[0]) == frozenset()
    assert len(site.fetched) == len(urls)


def test_a_rule_that_turns_out_wrong_is_taken_back():
    site, watch = Site("lang", only="/9"), PatternWatch(sample=3, recheck_every=4)
    urls = [f"{HOST}/page/{n}?lang={code}" for n in range(9) for code in ("de", "en", "fr")]
    assert site.crawl(urls, watch) == []
    assert watch.idle_parameters(urls[0]) == {"lang"}

    late = [f"{HOST}/page/9?lang={code}" for code in ("de", "en", "fr", "es", "it", "tr")]
    learned, answers = [], {}
    for url in late:
        answers[url] = watch.known(url)
        if answers[url] is None:
            learned.append(watch.learn(url, site.content(url)))
    wrong = {url for url in late if answers[url] == late[0]}
    doubtful = [url for each in learned for url in each.doubtful]
    assert wrong and wrong <= set(doubtful)
    assert watch.idle_parameters(urls[0]) == frozenset()
    assert all(watch.known(url) is None for url in wrong)
    # Now it takes twice as much to convince it.
    for url in urls[: 5 * 3]:
        watch.learn(url, site.content(url))
    assert watch.idle_parameters(urls[0]) == frozenset()


def test_the_helper_fetches_the_doubtful_ones_again():
    site, watch = Site("lang", only="/9"), PatternWatch(sample=3, recheck_every=2)
    urls = [f"{HOST}/page/{n}?lang={code}" for n in range(12) for code in ("de", "en", "fr", "es")]
    assert site.crawl(urls, watch) == []
    assert len(set(site.fetched)) == len(site.fetched)


def test_shapes_are_apart():
    watch = PatternWatch(sample=2)
    for number in range(3):
        for value in "ab":
            watch.learn(f"{HOST}/item/{number}?x={value}", b"%d" % number)
            watch.learn(f"{HOST}/list/{number}?x={value}", b"%d %s" % (number, value.encode()))
    assert watch.idle_parameters(f"{HOST}/item/77") == {"x"}
    assert watch.idle_parameters(f"{HOST}/list/77") == frozenset()
    assert watch.idle_parameters("http://other.example/item/77") == frozenset()


def test_one_record_per_content():
    watch = PatternWatch()
    assert watch.learn(HOST + "/a", b"same") == Learned(HOST + "/a")
    assert watch.learn(HOST + "/b", b"same") == Learned(HOST + "/a")
    assert watch.learn(HOST + "/a", b"new") == Learned(HOST + "/a")
    assert watch.learn(HOST + "/c", b"same") == Learned(HOST + "/c")
    assert [watch.known(HOST + path) for path in ("/a", "/b", "/d")] == [
        HOST + "/a",
        HOST + "/b",
        None,
    ]
    contents = fetch_distinct([HOST + "/x", HOST + "/y"], lambda url: bytes(2000), PatternWatch())
    assert contents[HOST + "/x"] is contents[HOST + "/y"]


def test_a_watch_can_be_used_for_a_second_run():
    watch, site = PatternWatch(), Site()
    urls = [HOST + "/a", HOST + "/b"]
    fetch_distinct(urls, lambda url: b"old", watch)
    contents = fetch_distinct(urls, lambda url: b"new" if url.endswith("a") else b"old", watch)
    assert contents == {urls[0]: b"new", urls[1]: b"old"}
    assert site.crawl(urls, watch) == []


def test_what_is_remembered_is_bounded():
    watch = PatternWatch(max_patterns=2, max_records=3)
    for shape in "abc":
        for number in range(10):
            watch.learn(f"{HOST}/{shape}/{number}", f"{shape}{number}".encode())
    assert watch.known(f"{HOST}/a/9") is None
    assert [n for n in range(10) if watch.known(f"{HOST}/c/{n}")] == [7, 8, 9]
    assert len(watch._first) == 3
    assert [len(p.records) for p in watch._patterns.values()] == [3, 3]
    assert [len(p.twins) for p in watch._patterns.values()] == [3, 3]

    many = PatternWatch(sample=2)
    for number in range(2000):
        pairs = "&".join(f"p{bit}=1" for bit in range(11) if number >> bit & 1)
        many.learn(f"{HOST}/x?{pairs}", b"same")
    (pattern,) = many._patterns.values()
    assert len(pattern.agreed) + len(pattern.rejected) <= 256


@pytest.mark.parametrize(
    "wrong", [{"sample": 0}, {"recheck_every": 1}, {"max_patterns": 0}, {"max_records": 0}]
)
def test_wrong_limits(wrong):
    with pytest.raises(ValueError, match="must be at least"):
        PatternWatch(**wrong)


def test_same_contents_as_fetching_all():
    site = Site("id", "size")
    urls = [
        f"{HOST}/shop?id={n}&size={size}&ref={ref}{part}"
        for n in range(12)
        for size in "sm"
        for ref in ("mail", "home", "news")
        for part in ("", "#x")
    ]
    assert fetch_distinct(urls, site.fetch, PatternWatch()) == fetch_all(urls, site.content)
    assert len(site.fetched) < len(urls) / 3
