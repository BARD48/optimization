import random

import pytest

from velopt.io.decide_before_download import Candidate, Selector
from velopt.io.decide_before_download.baseline import select_after

PDF = "application/pdf"


def is_pdf(body):
    return body.startswith(b"%PDF-")


@pytest.mark.parametrize(
    ("candidate", "reason"),
    [
        (Candidate("http://x/a.pdf"), None),
        (Candidate("http://x/a.PDF?x=1#y"), None),
        (Candidate("http://x/a.html"), "text/html"),
        (Candidate("http://x/a%2Ehtml"), "text/html"),
        (Candidate("http://x/a.pdf", name="b.html"), "text/html"),
        (Candidate("http://x/"), None),
        (Candidate("http://x/get.php"), None),
        (Candidate("http://x/GET.PHP?id=1"), None),
        (Candidate("http://x/get.cgi"), None),
        (Candidate("http://x/a.tar.gz"), None),
        (Candidate("http://x/get", type=PDF), None),
        (Candidate("http://x/get", type="Text/HTML; charset=utf-8"), "text/html"),
        (Candidate("http://x/get", type="application/octet-stream"), None),
        (Candidate("http://x/get", type="nonsense"), None),
        (Candidate("http://x/a.html", type=PDF), None),  # they disagree: a doubt
        (Candidate("http://x/a.pdf", type="text/html"), None),
        (Candidate("http://x/a.html", type="image/png"), "image/png"),
        (Candidate("http://x/a.pdf", size=100), None),
        (Candidate("http://x/a.pdf", size=101), "101 bytes"),
    ],
)
def test_what_rules_a_file_out(candidate, reason):
    assert Selector([PDF], max_bytes=100).refuses(candidate) == reason


def test_a_family_of_types():
    selector = Selector(["image/*", PDF], max_bytes=9)
    assert selector.refuses(Candidate("http://x/a.png")) is None
    assert selector.refuses(Candidate("http://x/a.pdf")) is None
    assert selector.refuses(Candidate("http://x/a.mp3")) == "audio/mpeg"


@pytest.mark.parametrize(
    ("candidate", "answer", "asked", "fetched"),
    [
        (Candidate("u/a.pdf", size=5), None, 0, True),
        (Candidate("u/a.html"), None, 0, False),
        (Candidate("u/a.pdf"), (PDF, 5), 1, True),
        (Candidate("u/a.pdf"), (PDF, 500), 1, False),
        (Candidate("u/a.pdf"), (None, None), 1, True),
        (Candidate("u/get"), ("text/html", 5), 1, False),
        (Candidate("u/get", size=5), ("text/html", None), 1, False),
        (Candidate("u/a.pdf"), ("text/html", 5), 1, True),
        (Candidate("u/get", type="image/png"), None, 0, False),
        (Candidate("u/get"), OSError("not allowed"), 1, True),
    ],
)
def test_when_head_is_asked(candidate, answer, asked, fetched):
    def head(url):
        if isinstance(answer, Exception):
            raise answer
        return answer

    selector = Selector([PDF], max_bytes=100, check=is_pdf)
    result = list(selector.select([candidate], lambda url: (None, b"%PDF-"), head))
    assert bool(result) == fetched
    assert (selector.asked, selector.downloaded, selector.skipped) == (asked, fetched, not fetched)


def test_lies_are_caught_after_the_download():
    bodies = {"liar.pdf": b"<html>", "long.pdf": b"%PDF-" + bytes(100), "good.pdf": b"%PDF-"}
    candidates = [Candidate(name, type=PDF, size=5) for name in bodies]
    selector = Selector([PDF], max_bytes=100, check=is_pdf)
    accepted = list(selector.select(candidates, lambda url: (PDF, bodies[url])))
    assert accepted == [(candidates[2], b"%PDF-")]
    assert selector.downloaded == 3


def test_without_a_check_the_type_received_decides():
    selector = Selector([PDF], max_bytes=100)
    plain = Candidate("u/get")
    assert selector.accepts(plain, "application/pdf; x=y", b"")
    assert not selector.accepts(plain, "text/html", b"")
    assert not selector.accepts(plain, None, b"")
    assert selector.accepts(Candidate("u/a.pdf"), "application/octet-stream", b"")
    assert not selector.accepts(Candidate("u/a.pdf"), "text/html", b"")
    assert selector.accepts(plain, PDF, bytes(100)) and not selector.accepts(plain, PDF, bytes(101))


@pytest.mark.parametrize("check", [None, is_pdf])
def test_same_files_as_filtering_afterwards(check):
    pick = random.Random(11)
    files, candidates = {}, []
    for number in range(500):
        real = pick.choice([PDF, "text/html", "image/png"])
        size = pick.choice([5, 90, 95, 96, 300])
        suffix = {PDF: "pdf", "text/html": "html", "image/png": "png"}[real]
        body = (b"%PDF-" if real == PDF else b"other") + bytes(size)
        url = f"u/{number}.{pick.choice([suffix, 'php', 'pdf'])}"
        files[url] = (pick.choice([real, real, "application/octet-stream"]), body)
        listed_type = pick.choice([real, None, PDF, "application/octet-stream"])
        listed_size = pick.choice([len(body), None, 1])
        candidates.append(Candidate(url, type=listed_type, size=listed_size))

    def head(url):
        if pick.random() < 0.2:
            raise OSError
        return files[url][0], len(files[url][1])

    selector = Selector([PDF], max_bytes=100, check=check)
    expected = list(select_after(selector, candidates, files.__getitem__))
    assert list(selector.select(candidates, files.__getitem__, head)) == expected
    assert 0 < len(expected) <= selector.downloaded < len(candidates) * 0.8
    assert selector.downloaded + selector.skipped == len(candidates)


def test_it_fetches_only_when_asked_for_the_next():
    fetched = []

    def get(url):
        fetched.append(url)
        if url == "bad.pdf":
            raise OSError("gone")
        return PDF, b""

    found = Selector([PDF], max_bytes=1).select(map(Candidate, ["a.pdf", "bad.pdf", "c.pdf"]), get)
    assert next(found)[0].url == "a.pdf" and fetched == ["a.pdf"]
    with pytest.raises(OSError):
        next(found)


def test_wrong_arguments():
    for types, limit in (([], 1), (PDF, 1), ([PDF], -1)):
        with pytest.raises(ValueError):
            Selector(types, max_bytes=limit)
