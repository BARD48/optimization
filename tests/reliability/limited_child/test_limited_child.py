import contextlib
import os
import socket
import subprocess
import sys
import threading

import pytest

from velopt.reliability.limited_child import ChildOutcome, optimized, run_limited
from velopt.reliability.limited_child.benchmark import SUITE

MIB = 1024 * 1024
# On Windows the python of a virtual environment is a small program that starts the real one.
PYTHON = getattr(sys, "_base_executable", None) or sys.executable
needs_memory_limit = pytest.mark.skipif(
    sys.platform == "darwin", reason="macOS does not enforce a limit on memory"
)

# Never more than 280 MiB, even if the limit did not work; the limit is 150 MiB.
HOG = "parts = []\nfor _ in range(28): parts.append(bytearray(10 << 20))"


def python(code, **options):
    options.setdefault("seconds", 10)
    return run_limited([PYTHON, "-I", "-S", "-c", code], **options)


def test_input_output_and_a_clean_end():
    before = threading.active_count()
    data = os.urandom(3 * MIB)
    result = python(
        "import sys, shutil; shutil.copyfileobj(sys.stdin.buffer, sys.stdout.buffer);"
        " print('done', file=sys.stderr)",
        stdin=data,
        max_output=len(data),
    )
    assert (result.outcome, result.code) == (ChildOutcome.OK, 0)
    assert result.stdout == data and result.stderr.strip() == b"done"
    assert 0 < result.seconds < 10
    assert threading.active_count() == before


def test_a_large_input_nobody_reads_blocks_nothing():
    result = python("print('no thanks')", stdin=bytes(5 * MIB))
    assert result.outcome is ChildOutcome.OK and result.stdout.strip() == b"no thanks"


def test_bad_input_is_a_failure_with_its_message():
    result = python("import sys; print('partial'); sys.exit('line 3 is wrong')", memory=None)
    assert (result.outcome, result.code) == (ChildOutcome.FAILED, 1)
    assert result.stdout.strip() == b"partial" and result.stderr.strip() == b"line 3 is wrong"


def test_an_endless_loop_meets_its_deadline():
    result = python("while True: pass", seconds=0.3)
    assert result.outcome is ChildOutcome.TIMED_OUT
    assert result.seconds < 5


def test_a_crash_is_not_a_failure():
    result = python("import os; os.abort()")
    assert result.outcome is ChildOutcome.CRASHED and result.code != 1


@needs_memory_limit
def test_a_memory_hog_is_told_apart_from_bad_input():
    result = python(HOG, memory=150 * MIB)
    assert result.outcome is ChildOutcome.OUT_OF_MEMORY
    bad = python("import sys; sys.exit('bad input')", memory=150 * MIB)
    assert bad.outcome is ChildOutcome.FAILED


@needs_memory_limit
def test_a_program_that_copes_with_the_limit_is_fine():
    code = f"try:\n    {HOG.splitlines()[0]}\n    {HOG.splitlines()[1]}\n"
    result = python(f"{code}except MemoryError:\n    print('coped')", memory=150 * MIB)
    assert result.outcome is ChildOutcome.OK and result.stdout.strip() == b"coped"


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows reports refused allocations")
def test_windows_knows_about_a_lack_of_memory_nobody_mentions():
    code = "import sys\ntry:\n    x = bytearray(200 << 20)\nexcept MemoryError:\n    sys.exit(3)"
    result = python(code, memory=100 * MIB)
    assert (result.outcome, result.code, result.stderr) == (ChildOutcome.OUT_OF_MEMORY, 3, b"")


@pytest.mark.skipif(sys.platform != "darwin", reason="only macOS lacks the limit")
def test_a_limit_the_system_does_not_have_is_not_pretended():
    with pytest.raises(NotImplementedError):
        python("print(1)", memory=150 * MIB)


@pytest.mark.parametrize("cap", [0, 100_000])
def test_a_flood_of_output_is_cut_and_the_child_ended(cap):
    result = python("while True: print('x' * 999)", max_output=cap)
    assert result.outcome is ChildOutcome.TOO_MUCH_OUTPUT
    assert len(result.stdout) == cap


def test_output_of_exactly_the_cap_is_fine():
    result = python("import sys; sys.stdout.write('x' * 5000)", max_output=5000)
    assert result.outcome is ChildOutcome.OK and len(result.stdout) == 5000


def test_only_the_end_of_a_long_error_output_is_kept():
    code = "import sys\nfor n in range(3000): print('warning', n, file=sys.stderr)\nsys.exit('end')"
    result = python(code)
    assert result.outcome is ChildOutcome.FAILED
    assert len(result.stderr) == optimized.ERROR_TAIL and result.stderr.strip().endswith(b"end")


def test_the_child_sees_no_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PASSWORD", "hunter2")
    code = "import os; print(sorted(os.environ)); print(os.environ['MODE'], os.getcwd())"
    result = python(code, env={"MODE": "strict"}, cwd=tmp_path)
    assert result.outcome is ChildOutcome.OK
    shown = result.stdout.decode()
    assert "DATABASE_PASSWORD" not in shown and "hunter2" not in shown
    assert "strict" in shown and tmp_path.name in shown


def test_a_grandchild_does_not_survive_the_normal_end_of_the_child():
    """It would keep the output pipe and its connection to this test open for a long time."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(10)
        connect = (
            "import socket, subprocess, sys, time\n"
            f"s = socket.create_connection(('127.0.0.1', {server.getsockname()[1]}))\n"
        )
        grandchild = f"{connect}s.sendall(b'grandchild'); time.sleep(20)"
        child = (
            f"{connect}subprocess.Popen([sys.executable, '-I', '-S', '-c', {grandchild!r}])\n"
            "s.sendall(b'child'); s.recv(1)"  # ends when both are known to be there
        )
        known = {}

        def meet_both():
            for _ in range(2):
                connection, _ = server.accept()
                connection.settimeout(10)
                known[connection.recv(20)] = connection
            known[b"child"].sendall(b"x")

        meeting = threading.Thread(target=meet_both, daemon=True)
        meeting.start()
        result = python(child)
        meeting.join(10)
        assert result.outcome is ChildOutcome.OK and set(known) == {b"child", b"grandchild"}
        known[b"child"].close()
        with known[b"grandchild"] as connection, contextlib.suppress(ConnectionResetError):
            assert connection.recv(1) == b""  # closed: the process is gone


def test_an_interruption_ends_the_child(monkeypatch):
    started, wait = [], subprocess.Popen.wait

    def interrupted(process, timeout=None):
        if process not in started:
            started.append(process)
            raise KeyboardInterrupt
        return wait(process, timeout)

    monkeypatch.setattr(subprocess.Popen, "wait", interrupted)
    with pytest.raises(KeyboardInterrupt):
        python("import time; time.sleep(20)", seconds=20)
    assert started[0].returncode is not None


@pytest.mark.parametrize("memory", [None, pytest.param(150 * MIB, marks=needs_memory_limit)])
def test_a_program_that_does_not_exist(memory):
    with pytest.raises(FileNotFoundError):
        run_limited(["velopt-has-no-such-program"], seconds=1, memory=memory)


@pytest.mark.parametrize(
    "wrong", [{"command": []}, {"seconds": 0}, {"memory": 0}, {"memory": -1}, {"max_output": -1}]
)
def test_impossible_limits(wrong):
    with pytest.raises(ValueError):
        run_limited(**{"command": [sys.executable], "seconds": 1, **wrong})


@pytest.mark.parametrize(
    ("code", "errors", "refused", "expected"),
    [
        (0, b"MemoryError", True, "OK"),
        (1, b"Traceback\n  File x\nMemoryError\r\n", False, "OUT_OF_MEMORY"),
        (1, b"numpy._ArrayMemoryError: Unable to allocate 8 GiB\n", False, "OUT_OF_MEMORY"),
        (-6, b"  what():  std::bad_alloc\n", False, "OUT_OF_MEMORY"),
        (1, b"MemoryError in the chapter title" + b"." * 400 + b"\nbad page\n", False, "FAILED"),
        (3, b"", True, "OUT_OF_MEMORY"),
        (3, b"", False, "FAILED"),
        (-11, b"", False, "CRASHED"),
        (0xC0000005, b"", False, "CRASHED"),
    ],
)
def test_how_an_end_is_judged(code, errors, refused, expected):
    assert optimized._judge(code, errors, refused) is ChildOutcome[expected]


def test_the_benchmark_gives_equal_results():
    data = SUITE.datasets["small"]()
    inside, child = (variant.run(data) for variant in SUITE.variants)
    assert inside == child != b""
