import random
from urllib.parse import quote, urlsplit

import pytest

from velopt.bench.servers import LocalServer, Reply, ask
from velopt.io.direct_transfer import Grant, LinkRefused, check_link, optimized, sign_link
from velopt.io.direct_transfer.benchmark import SUITE, Files

KEY = bytes(range(32))
KEYS = {"k1": KEY}
NOW = 1_700_000_000.25


def sign(name="a/b.txt", *, base="https://store.example/files/", now=NOW, **options):
    options = {"key_id": "k1", "key": KEY, **options}
    return sign_link(base, name, clock=lambda: now, **options)


def target(link):
    parts = urlsplit(link)
    return f"{parts.path}?{parts.query}"


def check(link, method="GET", *, now=NOW, keys=KEYS, prefix="/files/", **options):
    return check_link(method, target(link), keys=keys, prefix=prefix, clock=lambda: now, **options)


def refused(*arguments, **options):
    with pytest.raises(LinkRefused) as caught:
        check(*arguments, **options)
    return caught.value.reason


def test_a_link_grants_exactly_what_was_signed():
    link = sign(lifetime=60)
    assert link.startswith("https://store.example/files/a/b.txt?expires=1700000061&key=k1&sig")
    assert check(link) == Grant("GET", "a/b.txt", 1_700_000_061, "k1")
    upload = sign("x", method="PUT", max_bytes=10, content_type="image/svg+xml; charset=utf-8")
    grant = check(upload, "PUT", size=10, content_type="Image/SVG+xml; charset=UTF-8")
    assert (grant.max_bytes, grant.content_type) == (10, "image/svg+xml; charset=utf-8")


@pytest.mark.parametrize(
    "name",
    [
        "a",
        "a b",
        "a+b",
        "a%20b",
        "ü/ç/日本.txt",
        "a?b#c",
        "a&key=k2",
        "e\u0301",
        "a;b=c",
        "~",
        "a..",
    ],
)
def test_every_clear_name_comes_back_as_it_was(name):
    link = sign(name)
    assert urlsplit(link).fragment == "" and link.isascii()
    assert check(link).name == name


@pytest.mark.parametrize(
    "name", ["", "/a", "a/", "a//b", ".", "..", "a/../b", "./a", "a\\b", "a\nb", "a\0", "\x7f"]
)
def test_unclear_names_are_not_signed(name):
    with pytest.raises(ValueError, match="clear name"):
        sign(name)


@pytest.mark.parametrize("method", ["PUT", "HEAD", "DELETE", "get", "GET ", ""])
def test_another_method_is_refused(method):
    assert refused(sign(), method) == "signature"


def test_another_object_is_refused():
    link, other = sign("a.txt"), sign("b.txt")
    assert refused(link.replace("a.txt", "b.txt")) == "signature"
    signature = other.rpartition("=")[2]
    assert refused(f"{link.rpartition('=')[0]}={signature}") == "signature"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("expires=1700000301", "expires=1800000301"),
        ("expires=1700000301", "expires=01700000301"),
        ("expires=1700000301", "expires=%31700000301"),
        ("key=k1", "key=k2"),
        ("key=k1", "key=k1&key=k1"),
        ("max=10", "max=11"),
        ("&max=10", ""),
        ("&type=text%2Fplain", ""),
        ("text%2Fplain", "text%2Fhtml"),
        ("text%2Fplain", "text/plain"),
        ("/files/a/b.txt", "/files/a%2Fb.txt"),
        ("/files/a/b.txt", "/files/%61/b.txt"),
        ("/files/a/b.txt", "/files//a/b.txt"),
        ("/files/a/b.txt", "/files/c/../a/b.txt"),
        ("/files/a/b.txt", "/other/a/b.txt"),
        ("signature=", "note=&signature="),
    ],
)
def test_a_change_anywhere_is_refused(old, new):
    link = sign(method="PUT", max_bytes=10, content_type="text/plain")
    assert check(link, "PUT", size=5, content_type="text/plain")
    changed = link.replace(old, new)
    assert changed != link
    reason = refused(changed, "PUT", size=5, content_type="text/plain")
    assert reason in ("signature", "malformed")


def test_every_single_changed_character_is_refused():
    pick, link = random.Random(5), target(sign())
    for at in range(len(link)):
        other = pick.choice([c for c in "abc019/&=%?" if c != link[at]])
        with pytest.raises(LinkRefused):
            check_link("GET", link[:at] + other + link[at + 1 :], keys=KEYS, prefix="/files/")


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "/files/a",
        "/files/a?",
        "/files/a?expires=x&key=k1&signature=00",
        "/files/a?key=k1&signature=00",
        "/files/a?expires=1&signature=00",
        "/files/a?expires=1&key=k1&signature=00&a=1&b=2&c=3",
        "/files/ü?expires=1&key=k1&signature=00",
        "/files/%ff?expires=1&key=k1&signature=00",
        "/files/a?expires=" + "9" * 5000 + "&key=k1&signature=00",
    ],
)
def test_nonsense_is_refused_and_not_an_error(bad):
    with pytest.raises(LinkRefused) as caught:
        check_link("GET", bad, keys=KEYS, prefix="/files/")
    assert caught.value.reason == "malformed"


def test_the_link_ends_at_its_second():
    link = sign(lifetime=60)
    assert check(link, now=1_700_000_060.99)
    assert refused(link, now=1_700_000_061) == "expired"


def test_a_forged_link_does_not_learn_that_it_expired():
    link = sign(lifetime=60).replace("b.txt", "c.txt")
    assert refused(link, now=NOW + 1000) == "signature"


def test_limits_of_an_upload():
    link = sign(method="PUT", max_bytes=10, content_type="text/plain")
    good = {"size": 10, "content_type": "text/plain"}
    assert check(link, "PUT", **good)
    for size in (11, None, -1):
        assert refused(link, "PUT", **{**good, "size": size}) == "size"
    for kind in ("text/html", "text/plain; charset=x", None, ""):
        assert refused(link, "PUT", **{**good, "content_type": kind}) == "type"
    assert check(sign(method="PUT", max_bytes=0), "PUT", size=0).max_bytes == 0


def test_keys_can_be_changed_without_a_break():
    new_key = b"another key, just as long"
    old, new = sign(), sign(key_id="k2", key=new_key)
    both = {"k1": KEY, "k2": new_key}
    assert check(old, keys=both).key_id == "k1" and check(new, keys=both).key_id == "k2"
    assert refused(old, keys={"k2": new_key}) == "signature"
    assert refused(new, keys={"k2": KEY}) == "signature"


def test_the_signature_is_compared_in_constant_time(monkeypatch):
    compared = []
    real = optimized.hmac.compare_digest
    monkeypatch.setattr(
        optimized.hmac, "compare_digest", lambda a, b: compared.append((a, b)) or real(a, b)
    )
    link = sign()
    check(link)
    assert compared == [(target(link).encode(),) * 2]


@pytest.mark.parametrize(
    "options",
    [
        {"key": b"short"},
        {"key_id": ""},
        {"lifetime": 0},
        {"lifetime": float("inf")},
        {"method": "put"},
        {"method": "GET\n"},
        {"max_bytes": 5},
        {"content_type": "text/plain"},
        {"method": "PUT", "max_bytes": -1},
        {"method": "PUT", "content_type": "a\nb"},
        {"base": "http://store/?a=1"},
    ],
)
def test_wrong_arguments_are_refused(options):
    with pytest.raises(ValueError):
        sign(**options)


def test_a_store_without_a_proper_key_is_an_error_of_the_store():
    link = sign()
    with pytest.raises(ValueError, match="at least 16"):
        check(link, keys={"k1": b""})


def test_bases_with_and_without_a_path():
    assert target(sign("x", base="http://h")).startswith("/x?")
    assert check(sign("x", base="http://h"), prefix="/").name == "x"
    link = sign("x", base="http://h/my store")
    assert target(link).startswith("/my%20store/x?")
    assert check(link, prefix=quote("/my store/")).name == "x"
    assert check(link, prefix=quote("/my store")).name == "x"
    assert refused(link, prefix="/my") == refused(link, prefix="/your%20store") == "signature"


def test_a_real_client_uses_the_link_as_it_is():
    def store(request):
        grant = check_link(request.method, request.path, keys=KEYS)
        return Reply(grant.name.encode())

    with LocalServer(store) as server:
        name = "çok güzel/a+b & c?.txt"
        link = sign_link(server.url(), name, key_id="k1", key=KEY)
        assert ask(link).body.decode() == name


def test_the_application_carries_links_instead_of_files():
    outcomes = []
    for variant in SUITE.variants:
        world = variant.setup(Files(2, 40_000))
        try:
            outcomes.append(variant.run(world))
        finally:
            variant.teardown(world)
    relayed, direct = outcomes
    assert SUITE.equivalent(relayed, direct) and len(direct.stored) == 4
    assert relayed.through_application > 4 * 40_000
    assert direct.through_application < 5_000
