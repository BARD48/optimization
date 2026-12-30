import random
import subprocess
import sys
import threading

import pytest

from velopt.measurement.job_peak import (
    JobPeak,
    JobPeakBusy,
    ProcSource,
    baseline,
    optimized,
    parse_resident,
)
from velopt.measurement.job_peak.benchmark import IDLE, MIB, SimulatedProcess

STATUS = (
    "Name:\tpython3\nVmPeak:\t  310000 kB\nVmHWM:\t   {high} kB\nVmRSS:\t   {now} kB\nThreads:\t9\n"
)


def test_both_figures_are_read_from_their_own_lines():
    assert parse_resident(STATUS.format(high=52000, now=48000)) == (48000 * 1024, 52000 * 1024)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Name:\tkworker/0:1\nThreads:\t1\n",
        "VmRSS:\nVmHWM:\t-\n",
        "VmRSS:\t12 pages\nVmHWM: x kB",
    ],
)
def test_missing_or_strange_lines_are_unknown_and_not_zero(text):
    assert parse_resident(text) == (None, None)


def test_a_reported_zero_stays_a_zero():
    assert parse_resident("VmRSS:\t0 kB\nVmHWM:\t0 kB\n") == (0, 0)


def test_every_job_gets_its_own_peak_after_a_larger_one():
    process, pick = SimulatedProcess(), random.Random(4)
    for _ in range(300):
        levels = [pick.randrange(500) * MIB for _ in range(5)]
        with JobPeak(process) as job:
            process.run(levels)
        assert job.peak == job.at_most == IDLE + max(levels)
        assert job.before == IDLE and job.growth == max(levels)


def test_the_process_maximum_is_that_of_the_largest_job():
    process = SimulatedProcess()
    peaks = []
    for size in (800, 10):
        with baseline.JobPeak(lambda: process.highest) as job:
            process.run([size * MIB])
        peaks.append(job.peak)
    assert peaks == [IDLE + 800 * MIB] * 2


def test_without_a_reset_only_a_new_record_is_known():
    process, pick, highest = SimulatedProcess(can_reset=False), random.Random(5), IDLE
    known = 0
    for _ in range(300):
        level = pick.randrange(1, 4000) * MIB
        with JobPeak(process) as job:
            process.run([level])
        if IDLE + level > highest:
            highest, known = IDLE + level, known + 1
            assert job.peak == highest
        else:
            assert job.peak is None and job.growth is None
        assert job.at_most == highest
    assert 1 < known < 300


def test_a_reset_that_had_no_effect_is_noticed():
    class Pretender(SimulatedProcess):
        def reset(self):
            return True

    process = Pretender()
    process.run([700 * MIB])
    with JobPeak(process) as job:
        process.run([10 * MIB])
    assert job.peak is None and job.at_most == IDLE + 700 * MIB


def test_nothing_reported_is_unknown():
    class Silent:
        def reset(self):
            return True

        def read(self):
            return None, None

    with JobPeak(Silent()) as job:
        pass
    assert (job.before, job.peak, job.at_most, job.growth) == (None, None, None, None)


def test_the_files_of_the_system_are_used_as_documented(tmp_path):
    status, reset = tmp_path / "status", tmp_path / "clear_refs"
    status.write_text(STATUS.format(high=30000, now=30000))
    reset.write_text("")
    with JobPeak(ProcSource(tmp_path)) as job:
        assert reset.read_bytes() == b"5"
        assert job.peak is None  # nothing is claimed before the end
        status.write_text(STATUS.format(high=70000, now=30000))
    assert job.peak == 70000 * 1024 and job.growth == 40000 * 1024


def test_files_that_cannot_be_opened_mean_unknown(tmp_path):
    source = ProcSource(tmp_path / "missing")
    assert source.reset() is False and source.read() == (None, None)
    (tmp_path / "status").write_text(STATUS.format(high=30000, now=30000))
    (tmp_path / "clear_refs").mkdir()  # exists, but cannot be written
    assert ProcSource(tmp_path).reset() is False
    with JobPeak(ProcSource(tmp_path)) as job:
        pass
    assert job.peak is None and job.at_most == 30000 * 1024


def test_a_second_job_is_refused_and_the_first_goes_on():
    process, refused = SimulatedProcess(), []

    def other():
        try:
            with JobPeak(SimulatedProcess()):
                refused.append("no")
        except JobPeakBusy:
            refused.append("yes")

    with JobPeak(process) as job:
        with pytest.raises(JobPeakBusy), JobPeak(process):
            pass
        thread = threading.Thread(target=other)
        thread.start()
        thread.join(10)
        process.run([5 * MIB])
    assert refused == ["yes"] and job.peak == IDLE + 5 * MIB
    with JobPeak(process) as job:  # the refused ones did not free the place twice or keep it
        process.run([MIB])
    assert job.peak == IDLE + MIB


def test_an_error_passes_through_and_leaves_the_place_free():
    process = SimulatedProcess()
    job = JobPeak(process)
    with pytest.raises(KeyError, match="own"), job:
        process.run([7 * MIB])
        raise KeyError("own")
    assert job.peak == IDLE + 7 * MIB
    with job:  # the same object again
        process.run([2 * MIB])
    assert job.peak == IDLE + 2 * MIB


def test_a_source_that_fails_does_not_keep_the_place():
    class Broken(SimulatedProcess):
        def reset(self):
            raise OSError("gone")

    with pytest.raises(OSError, match="gone"), JobPeak(Broken()):
        pass
    with JobPeak(SimulatedProcess()) as job:
        pass
    assert job.peak == IDLE


def _fresh(code):
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)


def test_a_real_allocation_is_seen_on_this_system():
    _fresh(
        "from velopt.measurement import JobPeak\n"
        "with JobPeak() as job:\n"
        "    block = b'x' * (64 << 20)\n"
        "assert job.at_most is not None and job.at_most > 64 << 20, job.at_most\n"
        "assert job.peak == job.at_most, job.peak\n"
        "assert job.growth is None or 60 << 20 < job.growth < 90 << 20, job.growth\n"
    )


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="only Linux can reset the mark")
def test_on_linux_a_small_job_after_a_large_one_gets_its_own_peak():
    _fresh(
        "import mmap\n"
        "from velopt.measurement import JobPeak\n"
        "def job(size):\n"
        "    with JobPeak() as measured:\n"
        "        block = mmap.mmap(-1, size)\n"
        "        block.write(b'x' * 4096 * (size // 4096))\n"
        "        block.close()\n"
        "    return measured\n"
        "large, small = job(128 << 20), job(8 << 20)\n"
        "assert large.growth > 120 << 20, large.growth\n"
        "assert small.peak is not None and 4 << 20 < small.growth < 64 << 20, small.growth\n"
    )


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="Linux can reset the mark")
def test_elsewhere_a_small_job_after_a_large_one_is_unknown():
    _fresh(
        "import mmap\n"
        "from velopt.measurement import JobPeak\n"
        "with JobPeak() as large:\n"
        # Not bytes: an allocator may keep a freed block, and any small job then sets a record.
        "    block = mmap.mmap(-1, 64 << 20)\n"
        "    block.write(b'x' * (64 << 20))\n"
        "    block.close()\n"
        "with JobPeak() as small:\n"
        "    block = bytes(4096)\n"
        "assert large.peak is not None, large.at_most\n"
        "assert small.peak is None, (small.peak, large.peak)\n"
        "assert small.at_most >= large.peak\n"
    )


@pytest.mark.parametrize(
    ("system", "kind"),
    [
        ("linux", ProcSource),
        ("win32", optimized._WindowsSource),
        ("sunos5", optimized._PosixSource),
    ],
)
def test_each_system_has_its_source(monkeypatch, system, kind):
    monkeypatch.setattr(optimized.sys, "platform", system)
    assert isinstance(optimized._this_system(), kind)
