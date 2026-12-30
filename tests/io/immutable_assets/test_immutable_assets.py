import json
import random
import re

import pytest

from velopt.io.immutable_assets import AssetError, cache_headers, fingerprint_tree
from velopt.io.immutable_assets.benchmark import SUITE, make_site

NAME = re.compile(r"^(.*)\.([0-9a-f]{16})(\.[^./]*)?$")


def write(folder, files):
    for name, content in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return folder


def published(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in folder.rglob("*")
        if p.is_file() and p.name != ".assets.json"
    }


def build(tmp_path, files, **options):
    source, target = write(tmp_path / "source", files), tmp_path / "target"
    return fingerprint_tree(source, target, **options), published(target)


def rewritten(tmp_path, name, text, other="b.png", **options):
    """Publish one file that refers to another; returns its new text and the other's new name."""
    result, files = build(tmp_path, {name: text, other: b"content"}, **options)
    return files[result.names[name]].decode(), result.names[other]


def test_names_carry_a_digest_and_entries_do_not(tmp_path):
    files = {"index.html": "x", "app.min.js": "1", "a/LICENSE": "2", "favicon.ico": "3"}
    result, found = build(tmp_path, files)
    assert result.names["index.html"] == "index.html"
    assert result.names["favicon.ico"] == "favicon.ico"
    assert re.fullmatch(r"app\.min\.[0-9a-f]{16}\.js", result.names["app.min.js"])
    assert re.fullmatch(r"a/LICENSE\.[0-9a-f]{16}", result.names["a/LICENSE"])
    assert {n: found[p].decode() for n, p in result.names.items()} == files


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("a.html", '<img src="b.png">'),
        ("a.html", "<img SRC='./b.png'>"),
        ("a.html", "<img src=b.png>"),
        ("a.html", '<a href="b.png?x=1#top">'),
        ("a.html", '<a href="/b.png">'),
        ("a.html", '<img srcset="b.png 1x, http://other/b.png 2x">'),
        ("a.html", '<script type="module">import "./b.png"</script>'),
        ("a.html", '<p style="background: url(b.png)">'),
        ("a.svg", '<image href="b.png"/>'),
        ("a.css", "i { background: url(b.png) }"),
        ("a.css", "i { background: url( 'b.png' ) }"),
        ("a.css", '@import "b.png";'),
        ("a.js", "import x from './b.png'"),
        ("a.js", "fetch(`/b.png`)"),
        ("a.js", "x()\n//# sourceMappingURL=b.png\n"),
        ("a.webmanifest", '{"icons": [{"src": "b.png"}]}'),
    ],
)
def test_a_reference_follows_the_new_name(tmp_path, name, text):
    new, other = rewritten(tmp_path, name, text)
    before, after = text.split("b.png", 1)
    assert new == before + other + after


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("a.html", '<img src="missing.png"><img src="https://b.png/b.png"><img src="//cdn/b.png">'),
        ("a.html", '<img src="data:image/png;base64,b.png"> b.png <p title="b.png">'),
        ("a.html", '<img src="../b.png"><a href="#b.png"><a href="b.png/"><a href="">'),
        ("a.js", "open('b.png'); // read relative to the page, not to the script"),
        ("a.txt", "src='b.png' url(b.png)"),
        ("a.css", "url(http://[b.png)"),
    ],
)
def test_everything_else_stays_as_it_is(tmp_path, name, text):
    assert rewritten(tmp_path, name, text)[0] == text


def test_references_go_up_and_down_and_through_the_base(tmp_path):
    text = 'url(../img/my%20cat.png) url("/static/img/my cat.png") url(/img/my%20cat.png)'
    new, cat = rewritten(tmp_path, "css/a.css", text, "img/my cat.png", base="/static/")
    last = cat.removeprefix("img/").replace(" ", "%20")
    assert new == f'url(../img/{last}) url("/static/img/{last}") url(/img/my%20cat.png)'


def test_bytes_that_are_not_utf8_survive(tmp_path):
    css = b"/* \xff\xfe\r\n */ i { background: url(b.png) }\r\n"
    result, files = build(tmp_path, {"a.css": css, "b.png": b""})
    assert files[result.names["a.css"]] == css.replace(b"b.png", result.names["b.png"].encode())


def test_a_change_reaches_every_file_that_depends_on_it(tmp_path):
    files = {
        "index.html": '<link href="a.css"><script src="z.js">',
        "a.css": '@import "b.css";',
        "b.css": "url(c.png)",
        "c.png": "1",
        "z.js": "alone",
    }
    first, _ = build(tmp_path, files)
    second, found = build(tmp_path, {**files, "c.png": "2"})
    changed = {name for name in files if first.names[name] != second.names[name]}
    assert changed == {"a.css", "b.css", "c.png"}
    assert second.names["a.css"].encode() in found["index.html"]
    assert first.names["a.css"] in found  # still there for pages that are open


def test_one_name_never_changes_its_content(tmp_path):
    pick = random.Random(4)
    seen = {}
    for _ in range(8):
        files = {f"{n}.css": f"url({n + 1}.css) {pick.randrange(3)}" for n in range(3)}
        for name, content in build(tmp_path, files, grace=10**9)[1].items():
            assert seen.setdefault(name, content) == content
    assert all(NAME.match(name) for name in seen)


def test_the_result_depends_on_the_content_alone(tmp_path):
    files = {f"d/{n}.css": f"url({n + 1}.css)" for n in range(4)}
    one, _ = build(tmp_path / "1", files, clock=lambda: 1.0)
    two, _ = build(tmp_path / "2", dict(reversed(files.items())), clock=lambda: 2.0)
    assert one == two
    assert published(tmp_path / "1/target") == published(tmp_path / "2/target")
    manifests = [(tmp_path / n / "target/.assets.json").read_bytes() for n in "12"]
    assert manifests[0] == manifests[1]


def test_old_names_go_when_their_grace_period_is_over(tmp_path):
    now = [1000.0]

    def step(content, seconds):
        now[0] += seconds
        return build(tmp_path, {"a.js": content}, grace=60, clock=lambda: now[0])

    first, _ = step("1", 0)
    old = first.names["a.js"]
    second, files = step("2", 500)
    assert old in files and second.removed == ()
    _, files = step("2", 59)
    assert old in files
    third, files = step("2", 1)
    assert third.removed == (old,) and set(files) == {second.names["a.js"]}
    assert step("2", 1)[0].removed == ()


def test_a_name_that_comes_back_is_not_removed(tmp_path):
    now = [0.0]
    for content, seconds in [("1", 0), ("2", 10), ("1", 10), ("1", 1000)]:
        now[0] += seconds
        result, files = build(tmp_path, {"a.js": content}, grace=60, clock=lambda: now[0])
    assert files == {result.names["a.js"]: b"1"}


def test_files_that_nobody_listed_are_left_alone(tmp_path):
    write(tmp_path / "target", {"upload.bin": b"mine"})
    build(tmp_path, {"a.js": "1"}, grace=0)
    _, files = build(tmp_path, {"a.js": "2"}, grace=0)
    assert files["upload.bin"] == b"mine" and len(files) == 2


@pytest.mark.parametrize(
    "files",
    [
        {"a.js": "import './b.js'", "b.js": "import './c.js'", "c.js": "import './a.js'"},
        {"a.css": "url(a.css)"},
    ],
)
def test_a_circle_is_refused_and_nothing_is_written(tmp_path, files):
    with pytest.raises(AssetError, match=r"circle: a.* -> .*a"):
        build(tmp_path, files)
    assert not (tmp_path / "target").exists()


def test_entries_may_link_to_each_other(tmp_path):
    files = {"index.html": '<a href="b.html">', "b.html": '<a href="index.html">'}
    assert build(tmp_path, files)[1] == {n: t.encode() for n, t in files.items()}


def test_a_name_that_is_taken_by_other_content_is_refused(tmp_path):
    result, _ = build(tmp_path, {"a.js": "1"})
    (tmp_path / "target" / result.names["a.js"]).write_bytes(b"tampered")
    with pytest.raises(AssetError, match="other content"):
        build(tmp_path, {"a.js": "1", "index.html": "new"})
    assert "index.html" not in published(tmp_path / "target")


def test_files_without_a_reference_are_reported(tmp_path):
    files = {"index.html": '<img src="a.png">', "a.png": "", "forgotten.png": ""}
    assert build(tmp_path, files)[0].unreferenced == ("forgotten.png",)


def test_a_failed_write_leaves_the_old_page_and_no_work_file(tmp_path, monkeypatch):
    build(tmp_path, {"index.html": '<img src="a.png">', "a.png": "1"})
    before = published(tmp_path / "target")
    import velopt.io.immutable_assets.optimized as module

    real = module.os.replace

    def fail(work, path):
        if path.suffix == ".png":
            raise OSError("disk full")
        real(work, path)

    with monkeypatch.context() as patch:
        patch.setattr(module.os, "replace", fail)
        with pytest.raises(OSError, match="disk full"):
            build(tmp_path, {"index.html": '<img src="a.png">', "a.png": "2"})
    assert published(tmp_path / "target") == before
    result, files = build(tmp_path, {"index.html": '<img src="a.png">', "a.png": "2"})
    assert files["index.html"].decode() == f'<img src="{result.names["a.png"]}">'


def test_headers():
    forever = "public, max-age=31536000, immutable"
    for path in ("/a.0123456789abcdef.js", "x/LICENSE.0123456789abcdef"):
        assert cache_headers(path) == {"Cache-Control": forever}
    for path in (
        "/",
        "/index.html",
        "/a.0123456789abcdef.min.js",
        "/a.0123456789ABCDEF.js",
        "/a.js",
    ):
        assert cache_headers(path) == {"Cache-Control": "no-cache"}


def test_wrong_arguments_are_refused(tmp_path):
    source = write(tmp_path / "s", {"a.0123456789abcdef.html": "x"})
    with pytest.raises(AssetError, match="entry"):
        fingerprint_tree(source, tmp_path / "t")
    for options in ({"grace": -1}, {"base": "static/"}, {"base": "/static"}):
        with pytest.raises(ValueError, match="grace"):
            fingerprint_tree(source, tmp_path / "t", **options)
    for target in (source, source / "dist"):
        with pytest.raises(ValueError, match="outside"):
            fingerprint_tree(source, target)
    with pytest.raises(ValueError, match="folder"):
        fingerprint_tree(tmp_path / "missing", tmp_path / "t")
    write(tmp_path / "t", {".assets.json": "[]"})
    with pytest.raises(AssetError, match="list of names"):
        fingerprint_tree(write(tmp_path / "s2", {"a.js": ""}), tmp_path / "t")


def test_an_empty_tree(tmp_path):
    (tmp_path / "source").mkdir()
    result, files = build(tmp_path, {})
    assert dict(result.names) == {} and files == {}
    assert json.loads((tmp_path / "target/.assets.json").read_text())["names"] == {}


def test_after_the_first_visit_only_the_entry_is_asked_for():
    site = make_site(2, 100, 4)
    results = []
    for variant in SUITE.variants:
        host = variant.setup(site)
        try:
            results.append(variant.run(host))
        finally:
            variant.teardown(host)
    usual, digest = results
    assert digest.rendered == usual.rendered and usual.rendered[0] != usual.rendered[-1]
    assert usual.requests == 4 * 7
    assert digest.requests == 7 + 3 + 2  # all, then the entry, then the new image and its sheet
