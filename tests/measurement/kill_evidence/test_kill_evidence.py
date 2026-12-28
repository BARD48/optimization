import sys
from pathlib import Path

import pytest

from velopt.measurement.kill_evidence import (
    GroupCounters,
    KillEvidence,
    baseline,
    cgroup_folder,
    optimized,
    parse_events,
    read_counters,
)
from velopt.measurement.kill_evidence.benchmark import FATES, instance_of, judge, write_group


@pytest.fixture
def group(tmp_path):
    write_group(tmp_path, instance="a", own=2, total=7)
    return tmp_path


def evidence(folder):
    return KillEvidence(folder, identity=instance_of)


@pytest.mark.parametrize(
    ("text", "kills"),
    [
        ("low 0\nhigh 0\nmax 9\noom 4\noom_kill 3\noom_group_kill 1\n", 3),
        ("oom_kill 0\n", 0),
        ("low 0\nhigh 0\nmax 9\noom 4\n", None),
        ("", None),
        ("oom_kill\n", None),
        ("oom_kill many\n", None),
        ("oom_kill_disable 1\n", None),
    ],
)
def test_only_the_line_of_the_kills_is_read(text, kills):
    assert parse_events(text) == kills


@pytest.mark.parametrize(
    ("text", "folder"),
    [
        ("0::/\n", Path("/mnt")),
        ("0::/system.slice/job.service\n", Path("/mnt/system.slice/job.service")),
        ("12:memory:/old\n1:name=systemd:/x\n0::/new\n", Path("/mnt/new")),
        ("12:memory:/old\n", None),
        ("", None),
    ],
)
def test_the_group_of_a_process_is_found(text, folder):
    assert cgroup_folder(text, Path("/mnt")) == folder


def test_nothing_happened(group):
    verdict = evidence(group).verdict(0)
    assert (verdict.killed, verdict.kills, verdict.below, verdict.main_killed) == (
        False,
        0,
        0,
        False,
    )


def test_the_main_process_was_killed(group):
    watched = evidence(group)
    write_group(group, instance="a", own=3, total=8)
    for code in (-9, 137):
        verdict = watched.verdict(code)
        assert (verdict.killed, verdict.kills, verdict.below) == (True, 1, 0)
        assert verdict.main_killed is True


def test_a_child_was_killed_and_the_exit_code_does_not_show_it(group):
    watched = evidence(group)
    write_group(group, instance="a", own=4, total=9)
    verdict = watched.verdict(0)
    assert (verdict.killed, verdict.kills, verdict.below) == (True, 2, 0)
    assert verdict.main_killed is False
    assert not baseline.killed_for_memory(0)


def test_kills_in_groups_below_are_told_apart(group):
    watched = evidence(group)
    write_group(group, instance="a", own=3, total=10)
    verdict = watched.verdict()
    assert (verdict.killed, verdict.kills, verdict.below) == (True, 3, 2)
    assert verdict.main_killed is None and "not known" in verdict.reason


def test_a_sigkill_without_a_count_came_from_somebody_else(group):
    verdict = evidence(group).verdict(137)
    assert verdict.killed is False and verdict.main_killed is False
    assert "somebody else" in verdict.reason
    assert baseline.killed_for_memory(137)


def test_a_new_instance_hides_the_old_counters(group):
    watched = evidence(group)
    # Its counters are at zero, so "after minus before" would say that nothing happened.
    write_group(group, instance="b", own=0, total=0)
    verdict = watched.verdict(-9)
    assert verdict.killed is None and verdict.kills is None and "new instance" in verdict.reason
    # Even when the new one has reached the old number by itself.
    write_group(group, instance="b", own=2, total=7)
    verdict = watched.verdict()
    assert verdict.killed is True and verdict.kills is None and "7 in a new" in verdict.reason


def test_counters_that_fall_are_a_new_instance_whatever_the_identity_says(group):
    watched = evidence(group)
    write_group(group, instance="a", own=0, total=0)
    assert watched.verdict().killed is None


def test_a_folder_that_was_made_again_has_another_identity(tmp_path):
    folder = tmp_path / "job"
    folder.mkdir()
    write_group(folder, instance="", own=0, total=1)
    watched = KillEvidence(folder)
    assert watched.verdict().killed is False
    folder.rename(tmp_path / "gone")
    folder.mkdir()
    write_group(folder, instance="", own=0, total=1)
    assert "new instance" in watched.verdict().reason


def test_without_the_local_file_the_groups_below_are_unknown(group):
    (group / "memory.events.local").unlink()
    watched = evidence(group)
    write_group(group, instance="a", own=3, total=8)
    verdict = watched.verdict()
    assert verdict.killed is True and verdict.kills == 1 and verdict.below is None


@pytest.mark.parametrize("when", ["at the start", "now"])
@pytest.mark.parametrize("damage", ["missing", "empty", "binary"])
def test_what_cannot_be_read_is_unknown_and_not_no(group, when, damage):
    def spoil():
        file = group / "memory.events"
        if damage == "missing":
            file.unlink()
        else:
            file.write_bytes(b"" if damage == "empty" else b"\xff\xfe\x80")

    if when == "at the start":
        spoil()
        watched = evidence(group)
        write_group(group, instance="a", own=2, total=7)
    else:
        watched = evidence(group)
        spoil()
    verdict = watched.verdict(137)
    assert verdict.killed is None and verdict.main_killed is None and when in verdict.reason


def test_a_missing_folder_is_unknown(tmp_path):
    assert read_counters(tmp_path / "none") == GroupCounters(None, None, None)
    assert KillEvidence(tmp_path / "none").verdict(-9).killed is None


def test_a_group_that_changes_between_the_reads_has_no_identity(group):
    names = iter(["a", "b"])
    counters = read_counters(group, lambda folder: next(names))
    assert counters.identity is None
    watched = evidence(group)
    names = iter(["a", "b"])
    watched._identity = lambda folder: next(names)
    assert watched.verdict().killed is None


def test_every_fate_is_judged_right_or_unknown(tmp_path):
    answers = {fate.name: judge(tmp_path, fate).killed for fate in FATES}
    assert answers.pop("killed, then replaced") is None
    assert answers == {fate.name: fate.truth for fate in FATES if not fate.replaced}


def test_this_process_can_always_be_asked():
    verdict = KillEvidence().verdict()
    assert verdict.killed in (False, None)
    if not sys.platform.startswith("linux"):
        assert verdict.killed is None


def test_the_default_folder_comes_from_proc(monkeypatch, tmp_path):
    def read_text(self, *args, **kwargs):
        assert self == Path("/proc/self/cgroup")
        return "0::/jobs/7\n"

    monkeypatch.setattr(optimized.Path, "read_text", read_text)
    assert optimized._own_folder() == optimized.MOUNT / "jobs" / "7"
    monkeypatch.setattr(optimized.Path, "read_text", lambda self: "3:memory:/x\n")
    assert optimized._own_folder() == optimized.MOUNT
