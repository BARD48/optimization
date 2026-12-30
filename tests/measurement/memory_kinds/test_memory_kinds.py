import mmap
import subprocess
import sys

import pytest

import velopt.measurement
from velopt.measurement.memory_kinds import (
    MemoryKinds,
    baseline,
    benchmark,
    memory_kinds,
    optimized,
    parse_memory_kinds,
)

KIB = 1024
MIB = 1 << 20
STATUS = """Name:\tpython3
Umask:\t0002
State:\tS (sleeping)
Pid:\t4242
VmHWM:\t   52000 kB
VmRSS:\t   48000 kB
RssAnon:\t   30000 kB
RssFile:\t   17000 kB
RssShmem:\t    1000 kB
VmSwap:\t     128 kB
Threads:\t9
"""
ROLLUP = """5581e6a00000-7ffc1b5f2000 ---p 00000000 00:00 0                          [rollup]
Rss:               48000 kB
Pss:               21002 kB
Pss_Dirty:         16000 kB
Pss_Anon:          15000 kB
Pss_File:           5500 kB
Pss_Shmem:           500 kB
Swap:                128 kB
SwapPss:              64 kB
"""
# From before the proportional figure was split by kind.
OLD_ROLLUP = "00400000-7ffc1b5f2000 ---p 00000000 00:00 0  [rollup]\nRss: 48000 kB\nPss: 21002 kB\n"
KERNEL_THREAD = "Name:\tkworker/0:1\nState:\tI (idle)\nPid:\t17\nThreads:\t1\n"


def test_each_kind_comes_from_its_own_line():
    assert parse_memory_kinds(STATUS, ROLLUP) == MemoryKinds(
        total=21000 * KIB,
        heap=15000 * KIB,
        mapped_files=5500 * KIB,
        shared=500 * KIB,
        swapped=64 * KIB,
        basis="proportional",
    )


@pytest.mark.parametrize("rollup", [None, "", OLD_ROLLUP])
def test_without_a_split_rollup_the_status_file_is_used(rollup):
    assert parse_memory_kinds(STATUS, rollup) == MemoryKinds(
        total=48000 * KIB,
        heap=30000 * KIB,
        mapped_files=17000 * KIB,
        shared=1000 * KIB,
        swapped=128 * KIB,
        basis="resident",
    )


@pytest.mark.parametrize("rollup", [None, ROLLUP])
def test_the_parts_add_up_to_the_total(rollup):
    kinds = parse_memory_kinds(STATUS, rollup)
    assert kinds.heap + kinds.mapped_files + kinds.shared == kinds.total
    assert kinds.rest == 0


def test_unknown_is_none_and_never_zero():
    nothing = parse_memory_kinds(KERNEL_THREAD, None)
    assert nothing == MemoryKinds(None, None, None, None, None, "resident")
    assert nothing.rest is None
    only_total = parse_memory_kinds("VmRSS:\t   48000 kB\n", None)
    assert only_total == MemoryKinds(48000 * KIB, None, None, None, None, "resident")
    assert only_total.rest == only_total.total


def test_a_reported_zero_stays_a_zero():
    text = "Pss_Anon: 0 kB\nPss_File: 0 kB\nPss_Shmem: 0 kB\nSwapPss: 0 kB\n"
    assert parse_memory_kinds("", text) == MemoryKinds(0, 0, 0, 0, 0, "proportional")


@pytest.mark.parametrize("line", ["RssFile:", "RssFile:\t17000", "RssFile:\t-5 kB", "RssFile 5 kB"])
def test_a_line_of_another_form_is_unknown_and_leaves_the_rest_readable(line):
    text = STATUS.replace("RssFile:\t   17000 kB", line)
    kinds = parse_memory_kinds(text, None)
    assert kinds.mapped_files is None
    assert (kinds.total, kinds.heap, kinds.shared) == (48000 * KIB, 30000 * KIB, 1000 * KIB)
    assert kinds.rest == 17000 * KIB


def test_a_longer_name_is_not_taken_for_a_shorter_one():
    text = "Pss_Anon_Huge: 9 kB\nXPss_File: 9 kB\n" + ROLLUP
    assert parse_memory_kinds(STATUS, text) == parse_memory_kinds(STATUS, ROLLUP)


def test_the_rest_is_never_negative():
    assert MemoryKinds(100, 80, 60, None, None, "resident").rest == 0


def test_growth_is_told_by_kind():
    before = parse_memory_kinds(STATUS, ROLLUP)
    after = parse_memory_kinds(STATUS, ROLLUP.replace("  5500 kB", "905500 kB"))
    assert after.growth_since(before) == {
        "total": 900_000 * KIB,
        "heap": 0,
        "mapped_files": 900_000 * KIB,
        "shared": 0,
        "swapped": 0,
    }


def test_growth_of_an_unknown_kind_is_unknown():
    before = MemoryKinds(100, 40, None, 0, None, "resident")
    after = MemoryKinds(90, 70, 5, None, None, "resident")
    assert after.growth_since(before) == {
        "total": -10,
        "heap": 30,
        "mapped_files": None,
        "shared": None,
        "swapped": None,
    }


def test_readings_on_a_different_basis_are_not_compared():
    with pytest.raises(ValueError, match="resident with proportional"):
        parse_memory_kinds(STATUS, None).growth_since(parse_memory_kinds(STATUS, ROLLUP))


def test_one_number_calls_a_mapped_file_a_leak():
    start = benchmark.Usage(heap=200, mapped=40, shared=10, swapped=0)
    before = benchmark.proc_texts(start)
    mapped = benchmark.proc_texts(benchmark.Usage(200, 900, 10, 0))
    swapped = benchmark.proc_texts(benchmark.Usage(200, 40, 10, 700))
    assert baseline.looks_like_a_leak(before[0], mapped[0], 64 * MIB)
    assert not baseline.looks_like_a_leak(before[0], swapped[0], 64 * MIB)
    known = parse_memory_kinds(*before)
    assert parse_memory_kinds(*mapped).growth_since(known)["heap"] == 0
    assert parse_memory_kinds(*swapped).growth_since(known)["swapped"] == 700 * MIB


def test_the_benchmark_counts_the_mistakes_of_both():
    processes = benchmark.SUITE.datasets["small"]()
    usual, by_kind = (variant.run(processes) for variant in benchmark.SUITE.variants)
    assert benchmark.finds_plain_leaks(usual, by_kind)
    assert benchmark.SUITE.observe(usual) == {"false_alarms": 40, "missed": 20}
    assert benchmark.SUITE.observe(by_kind) == {"false_alarms": 0, "missed": 0}


def test_this_process_is_consistent():
    kinds = memory_kinds()
    if kinds.total is None:
        pytest.skip("this system reports nothing")
    assert kinds.total > MIB
    for part in (kinds.heap, kinds.mapped_files, kinds.shared):
        assert part is None or 0 <= part <= kinds.total
    assert 0 <= kinds.rest <= kinds.total


def test_a_real_allocation_is_heap():
    # In a new process: here the allocator may still hold freed memory and give out that.
    child = (
        "from velopt.measurement.memory_kinds import memory_kinds\n"
        "before = memory_kinds()\n"
        f"block = b'x' * {64 * MIB}\n"
        "print(memory_kinds().growth_since(before)['heap'])\n"
    )
    done = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True, check=True)
    if done.stdout.strip() == "None":
        pytest.skip("this system does not report private memory")
    assert int(done.stdout) > 48 * MIB


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="only Linux tells mapped files")
def test_a_real_mapped_file_is_no_heap(tmp_path):
    path = tmp_path / "index.bin"
    path.write_bytes(b"x" * (64 * MIB))
    before = memory_kinds()
    with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as view:
        touched = sum(view[offset] for offset in range(0, len(view), mmap.PAGESIZE))
        gained = memory_kinds().growth_since(before)
    assert touched > 0
    assert gained["heap"] < 16 * MIB
    assert gained["mapped_files"] + gained["shared"] > 48 * MIB  # shared when it is on tmpfs


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="/proc is a Linux interface")
def test_another_process_can_be_read_on_linux():
    command = [sys.executable, "-c", "print('ready', flush=True); input()"]
    pipe = subprocess.PIPE
    with subprocess.Popen(command, stdin=pipe, stdout=pipe) as child:
        try:
            assert child.stdout.readline().strip() == b"ready"
            assert memory_kinds(child.pid).total > MIB
        finally:
            child.communicate(b"\n", timeout=20)
    with pytest.raises(OSError):
        memory_kinds(child.pid)


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="allowed on Linux")
def test_another_process_is_refused_elsewhere():
    with pytest.raises(NotImplementedError):
        memory_kinds(1)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows structure")
def test_windows_says_what_it_does_not_know():
    kinds = memory_kinds()
    assert (kinds.mapped_files, kinds.shared, kinds.swapped) == (None, None, None)
    assert kinds.basis == "resident"


def test_an_unknown_system_reports_nothing(monkeypatch):
    monkeypatch.setattr(optimized.sys, "platform", "plan9")
    assert memory_kinds() == MemoryKinds(None, None, None, None, None, "resident")


def test_the_function_wins_over_its_folder_in_the_domain():
    assert velopt.measurement.memory_kinds is memory_kinds
