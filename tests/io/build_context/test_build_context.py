import os
import random
import re

import pytest

from velopt.io.build_context import IgnoreRules, context_report
from velopt.io.build_context import optimized as module
from velopt.io.build_context.baseline import whole_folder
from velopt.io.build_context.benchmark import SUITE


def make(root, *paths):
    for path in paths:
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"x" * len(path))
    return root


# lines, sent, not sent
TABLE = [
    ("", "a a/b .env", ""),
    ("# a\n\n   \n", "a #a", ""),
    ("a", "b a.txt b/a aa", "a a/b a/b/c"),
    ("a/", "b/a", "a a/b"),
    ("/a", "b/a", "a a/b"),
    ("./a", "b/a", "a"),
    ("a/b", "a a/c b x/a/b", "a/b a/b/c"),
    ("*.log", "a/b.log b.log.txt", "b.log .log x.log/y"),
    ("*/*.log", "b.log a/b/c.log", "a/b.log a/b.log/c"),
    ("a?c", "ac abbc a/c", "abc axc abc/d"),
    ("*", "", "a a/b .hidden"),
    ("**", "", "a a/b/c"),
    ("**/cache", "caches a/cached", "cache a/cache a/b/cache/c"),
    ("**/*.pyc", "a.py", "a.pyc a/b.pyc a/b/c.pyc"),
    ("a/**", "a b", "a/b a/b/c"),
    ("a/**/z", "a a/y z b/z", "a/z a/b/z a/b/c/z a/z/q"),
    ("**/a/**/b", "b a a/c", "a/b x/a/b x/a/y/b"),
    ("*.md\n!README.md", "README.md a/x.md", "x.md"),
    ("!README.md\n*.md", "", "README.md"),  # the last one decides
    ("*\n!src", "src src/a src/b/c", "a b/src"),
    ("*\n!src\nsrc/old", "src/a", "src/old src/old/a b"),
    ("a\n!a/b", "a/b a/b/c", "a/c a"),
    ("a\n!**/keep", "a/keep a/b/keep/c", "a/b a"),
    ("a\n!a/b/c\na/b", "x", "a/b/c a/b"),
    (".", "a a/b", ""),  # the root itself cannot be excluded
    ("a.b+(c)", "aXb+(c)", "a.b+(c)"),  # signs that mean something to regular expressions
    ("ü*", "u", "ü übung"),
    ("A", "a", "A"),
]


@pytest.mark.parametrize(("lines", "sent", "kept_out"), TABLE)
def test_the_documented_rules(lines, sent, kept_out):
    rules = IgnoreRules(lines)
    for path in sent.split():
        assert rules.excluded_by(path) is None, path
    for path in kept_out.split():
        assert rules.excluded_by(path) in lines.splitlines(), path


def simple(lines, path):
    """The documented rules once more, part by part and without any shortcut."""

    def fits(pattern, parts):
        if not pattern or not parts:
            return not parts and not pattern
        if pattern[0] == "**":
            if len(pattern) == 1:
                return True
            return any(fits(pattern[1:], parts[n:]) for n in range(len(parts)))
        one = re.escape(pattern[0]).replace(r"\*", ".*").replace(r"\?", ".")
        return bool(re.fullmatch(one, parts[0])) and fits(pattern[1:], parts[1:])

    parts, sent = path.split("/"), True
    for line in lines:
        pattern = line.removeprefix("!").strip("/").split("/")
        if any(fits(pattern, parts[:length]) for length in range(1, len(parts) + 1)):
            sent = line.startswith("!")
    return sent


@pytest.mark.parametrize("seed", range(4))
def test_random_rules_against_a_second_implementation(tmp_path, seed):
    pick = random.Random(seed)
    names = ["a", "b", "ab", "c.x", "d.x"]
    paths = set()
    for _ in range(15):
        parts = [pick.choice(names[:3]) + str(depth) for depth in range(pick.randint(0, 3))]
        paths.add("/".join([*parts, pick.choice(names)]))
    make(tmp_path, *paths)
    for _ in range(30):
        lines = [
            pick.choice(("", "", "!"))
            + "/".join(
                pick.choice(("**", "*", "a*", "?0", "b1", "a", "*.x", "ab0"))
                for _ in range(pick.randint(1, 3))
            )
            for _ in range(pick.randint(0, 5))
        ]
        report = context_report(tmp_path, lines)
        assert set(report.files) == {path for path in paths if simple(lines, path)}, lines
        rules = IgnoreRules(lines)
        assert set(report.files) == {path for path in paths if rules.excluded_by(path) is None}


def test_the_report_adds_up(tmp_path):
    make(tmp_path, "src/a.py", "src/deep/b.py", "top", "out/x.log", "out/y.txt")
    report = context_report(tmp_path, ["**/*.log", "top"])
    assert dict(report.files) == {"out/y.txt": 9, "src/a.py": 8, "src/deep/b.py": 13}
    assert dict(report.excluded) == {"out/x.log": "**/*.log", "top": "top"}
    assert report.total_bytes == 30
    assert report.by_entry() == [("src", 21), ("out", 9)]
    assert report.problems == []
    everything = whole_folder(tmp_path)
    assert everything.files == context_report(tmp_path).files


def test_an_excluded_folder_is_not_entered_unless_something_may_come_back(tmp_path, monkeypatch):
    make(tmp_path, "big/one/x", "big/two/x", "src/x")
    entered, real = [], os.scandir

    def scandir(path):
        entered.append(os.path.relpath(path, tmp_path).replace(os.sep, "/"))
        return real(path)

    monkeypatch.setattr(module.os, "scandir", scandir)

    def folders(*lines):
        entered.clear()
        report = context_report(tmp_path, lines)
        return sorted(entered), sorted(report.files)

    assert folders("big") == ([".", "src"], ["src/x"])
    assert folders("!big/one", "big") == ([".", "src"], ["src/x"])
    assert folders("big", "!src/x") == ([".", "src"], ["src/x"])
    assert folders("big", "!big/one") == ([".", "big", "big/one", "src"], ["big/one/x", "src/x"])


def test_required_files_that_are_not_sent_are_reported_with_the_reason(tmp_path):
    make(tmp_path, "app/main.py", "app/data.csv", "setup.cfg")
    report = context_report(
        tmp_path,
        ["**/*.csv"],
        required=["app/main.py", "./setup.cfg", "app/data.csv", "app/gone.py", "app"],
    )
    assert dict(report.missing) == {
        "app/data.csv": "excluded by '**/*.csv'",
        "app/gone.py": "not a file here",
        "app": "not a file here",
    }
    assert report.problems[0] == "required, but excluded by '**/*.csv': app/data.csv"


def test_the_limit_is_on_what_is_sent(tmp_path):
    make(tmp_path, "abc", "defgh")
    assert context_report(tmp_path, max_bytes=8).problems == []
    assert context_report(tmp_path, max_bytes=7).problems == [
        "8 bytes are more than the limit of 7"
    ]
    assert context_report(tmp_path, ["abc"], max_bytes=7).problems == []


def test_files_that_look_like_secrets_are_named(tmp_path):
    secrets = [".env", ".ENV.local", "certs/server.KEY", "home/.ssh/config", "id_rsa"]
    make(tmp_path, *secrets, ".env.example", "environment.py", "keys.txt", "src/key/a.py")
    report = context_report(tmp_path)
    assert report.suspicious == tuple(sorted(secrets))
    assert "looks like a secret: id_rsa" in report.problems
    assert context_report(tmp_path, [".*", "certs", "home", "id_*"]).suspicious == ()
    assert context_report(tmp_path, secret_names=["keys.*"]).suspicious == ("keys.txt",)


def test_symbolic_links_are_not_followed(tmp_path):
    make(tmp_path, "real/a")
    try:
        os.symlink(tmp_path, tmp_path / "loop", target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links need a privilege here")
    assert set(context_report(tmp_path).files) == {"real/a", "loop"}


@pytest.mark.parametrize("line", ["[ab]", "a\\b", "../x", "a**", "x/**.py", "!a**/b"])
def test_patterns_outside_of_the_subset_are_refused(line):
    with pytest.raises(ValueError, match=re.escape(repr(line))):
        IgnoreRules(["fine", line])


def test_an_empty_folder_and_a_missing_one(tmp_path):
    report = context_report(tmp_path, ["a"])
    assert (report.files, report.excluded, report.total_bytes) == ({}, {}, 0)
    with pytest.raises(FileNotFoundError):
        context_report(tmp_path / "nowhere")


def test_the_suite_sends_less_and_misses_nothing():
    project = SUITE.datasets["small"]()
    everything, chosen = (variant.run(project) for variant in SUITE.variants)
    assert SUITE.equivalent(everything, chosen)
    assert chosen.total_bytes * 3 < everything.total_bytes
    assert everything.suspicious == () and not chosen.suspicious
    assert ".env.example" in chosen.files and ".env" not in chosen.files
    assert not SUITE.equivalent(everything, context_report(project.root, "src", required=["src/x"]))
    project.remove()
