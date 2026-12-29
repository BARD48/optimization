import json
import random
from collections import Counter
from datetime import date

import pytest

from velopt.measurement.ratchet_gate import (
    Allowed,
    Tally,
    check_ratchet,
    line_counter,
    optimized,
    update_ratchet,
)

TODAY = date(2026, 3, 1)


def counters(*texts, files=4, name="slow"):
    found = [(f"f.py:{number}", text) for number, text in enumerate(texts)]
    return {name: lambda: Tally(files, found)}


@pytest.fixture
def path(tmp_path):
    return tmp_path / "ratchet.json"


def started(path, *texts, **options):
    assert update_ratchet(counters(*texts, **options), path, today=TODAY).passed
    return path


def check(path, *texts, allowed=(), today=TODAY, **options):
    return check_ratchet(counters(*texts, **options), path, allowed=allowed, today=today)


def test_equal_moved_and_reindented_pass(path):
    started(path, "a = slow(1)", "b = slow(2)")
    report = check(path, "      b   =  slow(2)", "a = slow(1)")
    assert report.passed and report.exit_code == 0 and not report.fallen


def test_a_higher_count_fails_and_names_what_is_new(path):
    started(path, "slow(1)")
    report = check(path, "slow(1)", "slow(2)", "slow(1)")
    assert report.exit_code == 1
    assert {(n.text, n.more, n.places) for n in report.new} == {
        ("slow(2)", 1, ("f.py:1",)),
        ("slow(1)", 1, ("f.py:0", "f.py:2")),
    }


def test_replacing_one_instance_by_another_is_new_although_the_count_is_equal(path):
    started(path, "slow(1)", "slow(2)")
    report = check(path, "slow(1)", "slow(3)")
    assert [n.text for n in report.new] == ["slow(3)"]
    assert not report.fallen


def test_a_lower_count_passes_asks_for_the_update_and_the_gain_is_kept(path):
    started(path, "slow(1)", "slow(2)")
    report = check(path, "slow(1)")
    assert report.passed and report.fallen == {"slow": (2, 1)}
    update_ratchet(counters("slow(1)"), path, today=TODAY)
    assert check(path, "slow(1)", "slow(2)").exit_code == 1


def test_an_update_never_raises_a_count(path):
    started(path, "slow(1)")
    before = path.read_bytes()
    report = update_ratchet(counters("slow(1)", "slow(2)"), path, today=TODAY)
    assert not report.passed and path.read_bytes() == before


def raising():
    raise OSError("gone")


@pytest.mark.parametrize(
    ("given", "reason"),
    [
        ({}, "did not run"),
        ({"slow": raising}, "failed"),
        (counters(files=0), "no files"),
        (counters("slow(1)", files=1), "files were seen"),
        (counters(), "nothing matched"),
        ({**counters("slow(1)"), **counters("x", name="other")}, "no baseline yet"),
    ],
)
def test_a_count_that_did_not_take_place_fails_and_lowers_nothing(path, given, reason):
    started(path, "slow(1)", "slow(2)")
    before = path.read_bytes()
    report = check_ratchet(given, path, today=TODAY)
    assert report.exit_code == 3 and any(reason in problem for problem in report.problems)
    if reason != "no baseline yet":
        assert not update_ratchet(given, path, today=TODAY).passed
        assert path.read_bytes() == before


def test_the_last_instance_and_a_dropped_pattern_have_to_be_named(path):
    started(path, "slow(1)")
    assert update_ratchet(counters(), path, today=TODAY, cleared=["slow"]).passed
    assert check(path).passed
    other = counters("x", name="other")
    assert not update_ratchet(other, path, today=TODAY).passed
    assert update_ratchet(other, path, today=TODAY, retired=["slow"]).passed
    assert list(json.loads(path.read_text())["patterns"]) == ["other"]


@pytest.mark.parametrize("content", [None, "", "{}", '{"version": 2}', "[1]"])
def test_a_missing_or_broken_baseline_fails(path, content):
    if content is not None:
        path.write_text(content)
    assert check(path, "slow(1)").exit_code == 3
    if content is not None:
        assert not update_ratchet(counters("slow(1)"), path, today=TODAY).passed
        assert path.read_text() == content


def test_no_counters_is_not_a_pass(path):
    started(path, "slow(1)")
    assert not check_ratchet({}, path, today=TODAY).passed
    assert not update_ratchet({}, path, today=TODAY, retired=["slow"]).passed


def test_an_exception_covers_one_instance_until_its_date(path):
    started(path, "slow(1)")
    allowed = [Allowed("slow", "slow(2)", "start-up only", date(2026, 3, 31))]
    assert check(path, "slow(1)", "slow(2)", allowed=allowed).passed
    assert check(path, "slow(1)", "slow(2)", "slow(2)", allowed=allowed).exit_code == 1
    last = check(path, "slow(1)", "slow(2)", allowed=allowed, today=date(2026, 3, 31))
    assert last.passed
    late = check(path, "slow(1)", "slow(2)", allowed=allowed, today=date(2026, 4, 1))
    assert late.exit_code == 1 and "expired" in late.notes[0]
    unused = check(path, "slow(1)", allowed=allowed)
    assert unused.passed and "matches nothing" in unused.notes[0]
    with pytest.raises(ValueError):
        Allowed("slow", "slow(2)", " ", TODAY)


def test_an_excepted_instance_does_not_enter_the_baseline(path):
    allowed = [Allowed("slow", "slow(2)", "for now", date(2026, 3, 31))]
    update_ratchet(counters("slow(1)", "slow(2)"), path, allowed=allowed, today=TODAY)
    assert check(path, "slow(1)", "slow(2)", today=date(2026, 5, 1)).exit_code == 1


def test_the_file_is_sorted_one_instance_per_line_and_independent_of_order(path, tmp_path):
    texts = [f'slow("{n}")' for n in range(30)]
    started(path, *texts)
    shuffled = random.Random(1).sample(texts, len(texts))
    assert started(tmp_path / "again.json", *shuffled).read_bytes() == path.read_bytes()
    keys = list(json.loads(path.read_text())["patterns"]["slow"]["instances"])
    assert keys == sorted(keys)
    assert sum(line.startswith("    ") for line in path.read_text().splitlines()) == 30


def test_a_failed_write_leaves_the_old_file_and_no_other(path, tmp_path, monkeypatch):
    started(path, "slow(1)", "slow(2)")
    before = path.read_bytes()

    def refuse(source, target):
        raise OSError("disk full")

    monkeypatch.setattr(optimized.os, "replace", refuse)
    with pytest.raises(OSError):
        update_ratchet(counters("slow(1)"), path, today=TODAY)
    assert path.read_bytes() == before and list(tmp_path.iterdir()) == [path]


def test_it_agrees_with_counting_texts_on_random_changes(path, tmp_path):
    pick = random.Random(7)
    for number in range(60):
        before = [f"slow({pick.randrange(6)})" for _ in range(pick.randrange(1, 9))]
        after = [f"slow({pick.randrange(6)})" for _ in range(pick.randrange(1, 9))]
        file = started(tmp_path / f"{number}.json", *before)
        report = check(file, *after)
        assert {n.text: n.more for n in report.new} == dict(Counter(after) - Counter(before))


def test_the_line_counter_counts_matches_and_proves_that_it_still_matches():
    files = {"a.py": "slow(1); slow(2)\nfast()\n", "b.py": ""}
    tally = line_counter(files.items, r"slow\(", sample="slow()")()
    assert tally.files == 2 and [place for place, _ in tally.found] == ["a.py:1", "a.py:1"]
    with pytest.raises(RuntimeError):
        line_counter(files.items, r"sloww\(", sample="slow()")()
