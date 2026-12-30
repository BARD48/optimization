import asyncio
import json
import subprocess
import sys
import textwrap

import pytest

from velopt.measurement.native_hang_dump import Gap, HangDump, optimized


class Timer:
    """Stands in for the timer of faulthandler, on clocks that the test moves."""

    def __init__(self):
        self.now = self.thread = self.process = 0.0
        self.deadline = None
        self.file = None
        self.calls = []

    def arm(self, seconds, file):
        self.calls.append(("arm", seconds))
        self.deadline, self.file = self.now + seconds, file

    def cancel(self):
        self.calls.append(("cancel",))
        self.deadline = None

    def away(self, seconds, thread=0.0, process=None):
        """Time passes; if the timer's moment comes, it writes, as the native thread would."""
        self.now += seconds
        self.thread += thread
        self.process += thread if process is None else process
        if self.deadline is not None and self.now >= self.deadline:
            self.file.write(b"Timeout!\nstack\n")
            self.deadline = None

    def watcher(self, path, **options):
        options = {"timeout": 1.0, "interval": 0.25, **options}
        return HangDump(
            path,
            clock=lambda: self.now,
            thread_clock=lambda: self.thread,
            process_clock=lambda: self.process,
            arm=self.arm,
            cancel=self.cancel,
            **options,
        )


def beat(dump):
    dump._next.cancel()
    dump._beat(asyncio.get_running_loop())


def run(body):
    return asyncio.run(asyncio.wait_for(body(), 10))


def test_a_loop_that_comes_back_in_time_is_not_dumped(tmp_path):
    timer = Timer()

    async def body():
        async with timer.watcher(tmp_path / "out") as dump:
            for _ in range(20):
                timer.away(0.7)
                beat(dump)
            assert dump.gaps() == [] and dump.dumps == 0
        assert timer.deadline is None

    run(body)
    assert (tmp_path / "out").read_bytes() == b""


@pytest.mark.parametrize(
    ("thread", "process", "kind"),
    [(2.0, 2.0, "computed"), (0.0, 1.9, "kept out"), (0.0, 0.0, "waited"), (0.6, 0.8, "mixed")],
)
def test_a_hang_is_dumped_and_its_processor_time_says_what_it_was(tmp_path, thread, process, kind):
    timer = Timer()

    async def body():
        async with timer.watcher(tmp_path / "out") as dump:
            timer.away(2.0, thread, process)
            beat(dump)
            return dump.gaps(), dump.dumps

    gaps, dumps = run(body)
    assert dumps == 1
    assert gaps == [Gap(2.0, thread, process, True)]
    assert gaps[0].kind == kind


@pytest.mark.parametrize(("limit", "expected"), [({"max_dumps": 3}, 3), ({"max_bytes": 20}, 2)])
def test_dumps_and_bytes_are_limited_and_gaps_are_still_recorded(tmp_path, limit, expected):
    timer = Timer()

    async def body():
        async with timer.watcher(tmp_path / "out", **limit) as dump:
            for _ in range(10):
                timer.away(2.0)
                beat(dump)
            assert dump.exhausted and dump.dumps == expected
            assert len(dump.gaps()) == 10

    run(body)
    assert (tmp_path / "out").read_bytes().count(b"Timeout!") == expected


def test_a_file_that_is_already_full_is_not_written_to(tmp_path):
    (tmp_path / "out").write_bytes(b"x" * 100)
    timer = Timer()

    async def body():
        async with timer.watcher(tmp_path / "out", max_bytes=100) as dump:
            timer.away(5.0)
            beat(dump)
            assert dump.exhausted

    run(body)
    assert (tmp_path / "out").stat().st_size == 100


def test_the_timer_has_one_owner(tmp_path):
    timer = Timer()

    async def body():
        async with timer.watcher(tmp_path / "a"):
            with pytest.raises(RuntimeError, match="owner"):
                timer.watcher(tmp_path / "b").start()
        second = timer.watcher(tmp_path / "b")
        second.start()
        second.stop()
        second.stop()

    run(body)
    assert optimized._owner is None


def test_a_failed_start_gives_the_ownership_back(tmp_path):
    def refuse(seconds, file):
        raise OSError("no")

    async def body():
        with pytest.raises(OSError):
            HangDump(tmp_path / "a", arm=refuse, cancel=lambda: None).start()
        assert optimized._owner is None
        with pytest.raises(OSError):
            Timer().watcher(tmp_path / "missing" / "a").start()
        assert optimized._owner is None

    run(body)


@pytest.mark.parametrize("ending", ["error", "cancel"])
def test_the_timer_is_cancelled_however_the_block_ends(tmp_path, ending):
    timer = Timer()

    async def body():
        ready = asyncio.Event()

        async def work():
            async with timer.watcher(tmp_path / "out"):
                ready.set()
                if ending == "error":
                    raise KeyError("x")
                await asyncio.Event().wait()

        task = asyncio.create_task(work())
        await ready.wait()
        if ending == "cancel":
            task.cancel()
        with pytest.raises((KeyError, asyncio.CancelledError)):
            await task

    run(body)
    assert timer.calls[-1] == ("cancel",) and timer.file.closed and optimized._owner is None


@pytest.mark.parametrize(("cost", "expected"), [(0.0, 0.01), (0.00005, 0.05), (0.01, 0.5)])
def test_the_interval_follows_the_measured_cost_of_arming(tmp_path, cost, expected):
    class Known(HangDump):
        def _measure(self):
            return cost

    async def body():
        timer = Timer()
        async with Known(tmp_path / "out", arm=timer.arm, cancel=timer.cancel) as dump:
            return dump.interval

    assert run(body) == pytest.approx(expected)


@pytest.mark.parametrize(
    "options",
    [{"timeout": 0}, {"interval": 1.0}, {"budget": 0}, {"max_dumps": 0}, {"max_bytes": 0}],
)
def test_wrong_options_are_refused(tmp_path, options):
    with pytest.raises(ValueError):
        HangDump(tmp_path / "out", **options)


def test_it_needs_a_running_loop(tmp_path):
    with pytest.raises(RuntimeError):
        HangDump(tmp_path / "out").start()
    assert optimized._owner is None and not (tmp_path / "out").exists()


CHILD = """
    import asyncio, json, sys, time
    from velopt.measurement.native_hang_dump import HangDump, baseline
    from velopt.measurement.native_hang_dump.example import letters_for, match_that_backtracks

    async def main(path, letters):
        async with (
            baseline.WatcherThread(timeout=0.1, interval=0.01) as watcher,
            HangDump(path, timeout=0.1, interval=0.02) as dump,
        ):
            await asyncio.sleep(0.05)
            start = time.perf_counter()
            match_that_backtracks(letters)
            held = time.perf_counter() - start
            await asyncio.sleep(0.05)
        gap = max(dump.gaps(), key=lambda g: g.seconds)
        print(json.dumps({
            "held": held,
            "looks": [at - start for at, names in watcher.seen if "match_that_backtracks" in names],
            "dumps": dump.dumps,
            "kind": gap.kind,
            "arm_cost": dump.arm_cost,
        }))

    asyncio.run(main(sys.argv[1], letters_for(0.4)))
"""


@pytest.mark.skipif(
    not getattr(sys, "_is_gil_enabled", lambda: True)(), reason="needs the global lock"
)
def test_a_real_function_that_keeps_the_lock_is_on_the_dumped_stack(tmp_path):
    done = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(CHILD), str(tmp_path / "out")],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    found = json.loads(done.stdout)
    text = (tmp_path / "out").read_text(errors="replace")
    assert found["held"] > 0.15
    # A watcher in Python gets to look only when the call is over.
    assert all(at >= 0.75 * found["held"] for at in found["looks"])
    assert found["dumps"] == 1 and text.count("Timeout (") == 1
    assert "in match_that_backtracks" in text
    assert found["kind"] == "computed"
