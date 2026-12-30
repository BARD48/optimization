import os
import subprocess
import sys
import types

import pytest

from velopt.measurement.process_memory import (
    MemorySnapshot,
    baseline,
    optimized,
    parse_linux,
    process_memory,
    total,
)
from velopt.measurement.process_memory.benchmark import worker_group

STATUS = """Name:\tpython3
Umask:\t0002
State:\tS (sleeping)
Pid:\t4242
VmPeak:\t  310000 kB
VmSize:\t  300000 kB
VmHWM:\t   52000 kB
VmRSS:\t   48000 kB
RssAnon:\t   30000 kB
VmSwap:\t     128 kB
Threads:\t9
"""
ROLLUP = """5581e6a00000-7ffc1b5f2000 ---p 00000000 00:00 0                          [rollup]
Rss:               48000 kB
Pss:               21000 kB
Pss_Dirty:         16000 kB
Pss_Anon:          15000 kB
Shared_Clean:      30000 kB
Private_Clean:      2000 kB
Private_Dirty:     16000 kB
Swap:                128 kB
SwapPss:             128 kB
"""
# A kernel thread has a status file without any memory line.
KERNEL_THREAD = "Name:\tkworker/0:1\nState:\tI (idle)\nPid:\t17\nThreads:\t1\n"


def test_every_figure_is_read_from_its_own_line():
    assert parse_linux(STATUS, ROLLUP) == MemorySnapshot(
        rss=48000 * 1024,
        peak_rss=52000 * 1024,
        pss=21000 * 1024,
        private=18000 * 1024,
        swap=128 * 1024,
    )


def test_what_is_not_reported_is_none_and_never_zero():
    without_rollup = parse_linux(STATUS, None)
    assert without_rollup.rss == 48000 * 1024
    assert without_rollup.pss is None and without_rollup.private is None
    assert parse_linux(KERNEL_THREAD, "") == MemorySnapshot(rss=None, peak_rss=None)


def test_a_reported_zero_stays_a_zero():
    snapshot = parse_linux("VmSwap:\t       0 kB\n", "Pss: 0 kB\nPrivate_Dirty: 0 kB\n")
    assert (snapshot.swap, snapshot.pss, snapshot.private, snapshot.rss) == (0, 0, 0, None)


def test_a_group_is_the_sum_of_shares_and_not_of_resident_memory():
    group = worker_group(processes=8, shared_kib=80_000, private_kib=1_000)
    snapshots = [parse_linux(status, rollup) for status, rollup in group.files]
    assert total(snapshots) == group.truth == (80_000 + 8 * 1_000) * 1024
    assert baseline.total(status for status, _ in group.files) == 8 * 81_000 * 1024


def test_one_unknown_member_makes_the_total_unknown():
    known = parse_linux(STATUS, ROLLUP)
    assert total([known, parse_linux(STATUS, None)]) is None
    assert total([known, known]) == 2 * 21000 * 1024
    assert total([]) == 0


def test_this_process_has_a_peak_and_no_invented_figures():
    now = process_memory()
    assert now.peak_rss is not None and now.peak_rss > 1 << 20
    if now.rss is not None:
        assert 1 << 20 < now.rss <= now.peak_rss
    if not sys.platform.startswith("linux"):
        assert now.pss is None and now.private is None and now.swap is None


def test_the_peak_grows_with_memory_that_is_really_used():
    # In a fresh process, because an earlier test may already have pushed this one's peak up.
    code = (
        "from velopt.measurement import process_memory\n"
        "before = process_memory()\n"
        "block = b'x' * (64 << 20)\n"
        "after = process_memory()\n"
        "assert after.peak_rss - before.peak_rss > 48 << 20, (before, after)\n"
        "assert before.rss is None or after.rss - before.rss > 48 << 20, (before, after)\n"
        "del block\n"
        "assert process_memory().peak_rss > after.peak_rss - (1 << 20)\n"  # Linux rounds a little
    )
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="/proc exists on Linux only")
def test_another_process_can_be_read_until_it_has_ended():
    child = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    try:
        assert process_memory(child.pid).peak_rss > 0
    finally:
        child.communicate(b"\n", timeout=30)
    with pytest.raises((FileNotFoundError, ProcessLookupError)):
        process_memory(child.pid)


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="Linux can read other processes")
def test_another_process_is_refused_where_it_cannot_be_read():
    with pytest.raises(NotImplementedError, match="Linux"):
        process_memory(os.getpid())


@pytest.mark.parametrize(("system", "scale"), [("darwin", 1), ("freebsd14", 1024)])
def test_other_systems_report_the_peak_only(monkeypatch, system, scale):
    usage = types.SimpleNamespace(ru_maxrss=5000)
    fake = types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda who: usage)
    monkeypatch.setitem(sys.modules, "resource", fake)
    monkeypatch.setattr(optimized.sys, "platform", system)
    assert process_memory() == MemorySnapshot(rss=None, peak_rss=5000 * scale)


def test_the_function_wins_over_its_folder_in_the_domain():
    code = (
        "import velopt.measurement.process_memory.optimized\n"
        "from velopt.measurement import process_memory\n"
        "assert process_memory().peak_rss\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)
