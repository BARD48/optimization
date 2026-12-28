import re
import sys
import time
from dataclasses import replace

import pytest

from velopt.measurement.run_gate import (
    MachineReading,
    RunConditions,
    baseline,
    optimized,
    parse_proc_stat,
    read_machine,
)

BEFORE = MachineReading(
    monotonic=100.0,
    wall=5000.0,
    own_cpu=10.0,
    all_cpu=800.0,
    cpus=4,
    free_disk=50 << 30,
    digest="v1",
)
AFTER = replace(BEFORE, monotonic=110.0, wall=5010.0, own_cpu=19.0, all_cpu=810.0)


def judge(before=BEFORE, after=AFTER, **limits):
    return RunConditions(**limits).judge(before, after)


def test_a_quiet_run_is_valid():
    result = judge()
    assert result.valid and result.reasons == () and result.unknown == ()
    assert result.foreign_cpu == pytest.approx(1 / 40)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"all_cpu": 830.0}, "others used 52% of the processors, 10% is allowed"),
        ({"free_disk": 5 << 20}, "only 5 MiB"),
        ({"wall": 5012.5}, r"moved by \+2.5 s"),
        ({"wall": 1410.0}, r"moved by -3600.0 s"),
        ({"digest": "v2"}, "files under test changed"),
    ],
)
def test_each_disturbance_is_named(change, reason):
    result = judge(after=replace(AFTER, **change))
    assert not result.valid and len(result.reasons) == 1
    assert re.search(reason, result.reasons[0])


def test_all_reasons_are_listed():
    bad = replace(AFTER, all_cpu=850.0, free_disk=0, wall=0.0, digest="v2")
    assert len(judge(after=bad).reasons) == 4


def test_a_disk_that_was_full_at_the_start_counts_too():
    assert not judge(before=replace(BEFORE, free_disk=0)).valid


def test_the_own_work_is_not_foreign():
    busy = replace(AFTER, own_cpu=49.0, all_cpu=840.0)
    result = judge(after=busy)
    assert result.valid and result.foreign_cpu == pytest.approx(0.025)
    # The two clocks are not read at the same instant: a little less than nothing is nothing.
    assert judge(after=replace(AFTER, all_cpu=808.0)).foreign_cpu == 0


def test_the_limits_can_be_chosen():
    noisy = replace(AFTER, all_cpu=830.0, wall=5020.0, free_disk=1 << 20)
    assert judge(after=noisy, max_foreign_cpu=0.6, max_clock_step=60, min_free_disk=0).valid


def test_what_is_not_reported_is_unknown_and_not_good():
    result = judge(after=replace(AFTER, all_cpu=None, free_disk=None))
    assert result.valid and result.foreign_cpu is None
    assert [line.partition(":")[0] for line in result.unknown] == ["foreign CPU", "free disk"]


def test_a_very_short_run_says_nothing_about_the_processors():
    short = replace(BEFORE, monotonic=100.05, wall=5000.05, all_cpu=900.0)
    result = judge(after=short)
    assert result.valid and "too short" in result.unknown[0]


def test_the_block_takes_two_readings_also_when_it_fails():
    readings = iter([BEFORE, replace(AFTER, digest="v2"), BEFORE, AFTER])
    conditions = RunConditions(read=lambda: next(readings))
    with pytest.raises(KeyError), conditions:
        assert conditions.result is None
        raise KeyError("x")
    assert not conditions.result.valid
    with conditions:
        assert conditions.result is None  # the old result is gone
    assert conditions.result.valid


def test_changed_files_are_noticed(tmp_path):
    source, other = tmp_path / "a.py", tmp_path / "b.py"
    source.write_text("one")
    options = {"files": [source, other], "min_free_disk": 0, "max_foreign_cpu": 1.0}
    with RunConditions(**options) as same:
        pass
    with RunConditions(**options) as edited:
        source.write_text("two")
    with RunConditions(**options) as appeared:
        other.write_text("new")
    assert same.result.valid
    for conditions in (edited, appeared):
        assert conditions.result.reasons == ("the files under test changed during the run",)


def test_the_order_of_the_files_does_not_matter(tmp_path):
    for name in "ab":
        (tmp_path / name).write_text(name)
    one = read_machine([tmp_path / "a", tmp_path / "b"]).digest
    assert one == read_machine([tmp_path / "b", tmp_path / "a"]).digest is not None
    assert read_machine().digest is None


def test_a_linux_status_text_is_parsed():
    text = "cpu  1000 200 300 90000 500 10 20 70 400 0\ncpu0 500 100 150 45000 250 5 10 35 200 0\n"
    assert parse_proc_stat(text, 100) == (1000 + 200 + 300 + 10 + 20 + 70) / 100
    assert parse_proc_stat("cpu 1 1 1 1 1 1 1\n", 1) == 5
    assert parse_proc_stat("intr 5\n", 100) is None and parse_proc_stat("", 100) is None


def test_real_readings_move_with_the_work():
    before = read_machine()
    end = time.perf_counter() + 0.3
    while time.perf_counter() < end:
        sum(range(1000))
    after = read_machine()
    assert after.monotonic - before.monotonic >= 0.28 and after.own_cpu > before.own_cpu
    assert after.cpus >= 1 and after.free_disk is not None
    if sys.platform == "win32" or sys.platform.startswith("linux"):
        assert after.all_cpu > before.all_cpu
        assert 0 <= judge(before, after).foreign_cpu <= 1.05


def test_another_system_reports_no_processor_time(monkeypatch):
    monkeypatch.setattr(optimized.sys, "platform", "sunos5")
    assert read_machine().all_cpu is None


def test_a_folder_that_does_not_exist_has_no_free_disk(tmp_path):
    assert read_machine(folder=tmp_path / "missing").free_disk is None


@pytest.mark.parametrize(
    "limits", [{"max_foreign_cpu": 1.1}, {"min_free_disk": -1}, {"max_clock_step": 0}]
)
def test_impossible_limits_are_refused(limits):
    with pytest.raises(ValueError):
        RunConditions(**limits)


def test_the_baseline_accepts_anything():
    assert baseline.accept(lambda: 5) == (5, True)
