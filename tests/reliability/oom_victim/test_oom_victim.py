"""No test here uses up memory: kills are simulated, and the mark is an ordinary file elsewhere."""

import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from velopt.reliability.oom_victim import (
    ExpendableLost,
    optimized,
    prefer_as_victim,
    run_expendable,
    spawn_expendable,
    was_killed,
)
from velopt.reliability.oom_victim.benchmark import SUITE

PYTHON = [sys.executable, "-I", "-S", "-c"]
KILLED = (
    "import os, signal\n"
    "if hasattr(signal, 'SIGKILL'): os.kill(os.getpid(), signal.SIGKILL)\n"
    "os._exit(137)\n"
)
on_linux = pytest.mark.skipif(
    not os.path.exists(optimized.MARK_FILE), reason="only Linux has the mark"
)


@pytest.mark.parametrize(
    ("before", "after"), [("0", "500"), ("-1000\n", "500"), ("499", "500"), ("500", "500")]
)
def test_the_own_mark_is_raised(tmp_path, before, after):
    mark = tmp_path / "mark"
    mark.write_text(before)
    assert prefer_as_victim(path=mark) and mark.read_text() == after


def test_a_higher_mark_is_never_lowered(tmp_path):
    mark = tmp_path / "mark"
    mark.write_text("900\n")
    assert prefer_as_victim(300, path=mark) and mark.read_text() == "900\n"


def test_a_system_without_the_mark_is_reported_and_nothing_is_created(tmp_path):
    assert prefer_as_victim(path=tmp_path / "missing") is False
    assert list(tmp_path.iterdir()) == []
    assert prefer_as_victim(path=tmp_path) is False
    (tmp_path / "odd").write_text("not a number")
    assert prefer_as_victim(path=tmp_path / "odd") is False


def test_a_mark_that_does_not_stick_is_reported(tmp_path, monkeypatch):
    mark = tmp_path / "mark"
    mark.write_text("0")
    monkeypatch.setattr(optimized.Path, "write_text", lambda *arguments: 3)
    assert prefer_as_victim(path=mark) is False


@pytest.mark.parametrize("score", [0, -1000, 1001])
def test_only_a_raise_can_be_asked_for(tmp_path, score):
    for call in (
        lambda: prefer_as_victim(score, path=tmp_path / "mark"),
        lambda: spawn_expendable([*PYTHON, ""], score=score),
    ):
        with pytest.raises(ValueError, match="between 1 and 1000"):
            call()


def test_an_unmarked_child_still_runs(tmp_path):
    process, marked = spawn_expendable(
        [*PYTHON, "print('ran')"], path=tmp_path / "missing", stdout=subprocess.PIPE
    )
    with process:
        output, _ = process.communicate(timeout=30)
    assert (marked, output.strip(), process.returncode) == (False, b"ran", 0)


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX shell")
@pytest.mark.parametrize(("before", "after"), [("0", "700"), ("900", "900")])
def test_the_shell_line_raises_the_mark_and_becomes_the_program(
    tmp_path, monkeypatch, before, after
):
    mark = tmp_path / "a mark"
    mark.write_text(before + "\n")
    monkeypatch.setattr(optimized, "_SHELL", shutil.which("sh"))
    arguments = ["a b", "$x", "$(ls)"]
    if sys.platform != "win32":  # there, shells change these on the way to or from the program
        arguments += ["*", '"q"', "it's", ""]
    process, marked = spawn_expendable(
        [*PYTHON, "import sys; print(sys.argv[1:]); sys.exit(3)", *arguments],
        score=700,
        path=mark,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    with process:
        output, errors = process.communicate(timeout=30)
    assert marked and mark.read_text().strip() == after
    assert output.decode().strip() == repr(arguments)
    assert process.returncode == 3 and errors == b""


@on_linux
def test_on_linux_the_child_and_its_children_carry_the_mark():
    before = Path(optimized.MARK_FILE).read_text()
    code = (
        "import subprocess, sys\n"
        "print(open('/proc/self/oom_score_adj').read().strip())\n"
        "sys.stdout.flush()\n"
        "subprocess.run(['cat', '/proc/self/oom_score_adj'], check=True)\n"
    )
    done = run_expendable([*PYTHON, code], score=1000)
    assert done.stdout.split() == [b"1000", b"1000"]
    code = (
        "from velopt.reliability.oom_victim import prefer_as_victim\n"
        "print(prefer_as_victim(1000), open('/proc/self/oom_score_adj').read())\n"
    )
    own = subprocess.run([sys.executable, "-c", code], capture_output=True, check=True, timeout=30)
    assert own.stdout.split() == [b"True", b"1000"]
    assert Path(optimized.MARK_FILE).read_text() == before


def test_a_program_that_does_not_exist_is_an_error():
    with pytest.raises(OSError, match=r"."):
        spawn_expendable(["no-such-program-here"])


def test_a_killed_child_is_started_again(tmp_path):
    first = tmp_path / "first"
    code = (
        f"import os\nif not os.path.exists({str(first)!r}):\n"
        f"    open({str(first)!r}, 'w').close()\n"
        + "".join(f"    {line}\n" for line in KILLED.splitlines())
        + "import sys; print(sys.stdin.read()[::-1])"
    )
    losses = []
    done = run_expendable([*PYTHON, code], stdin=b"abc", before_retry=losses.append, timeout=30)
    assert (done.returncode, done.stdout.strip(), losses) == (0, b"cba", [1])


def test_the_number_of_attempts_is_bounded():
    losses = []
    with pytest.raises(ExpendableLost, match="3 attempts"):
        run_expendable([*PYTHON, KILLED], attempts=3, before_retry=losses.append, timeout=30)
    assert losses == [1, 2]


def test_an_error_of_the_program_itself_is_not_repeated():
    code = "import sys; sys.stderr.write('bad input'); sys.exit(2)"
    done = run_expendable([*PYTHON, code], attempts=5, before_retry=pytest.fail, timeout=30)
    assert (done.returncode, done.stderr) == (2, b"bad input")


def test_a_timeout_ends_the_child_and_is_not_a_loss(monkeypatch):
    started = []
    popen = subprocess.Popen
    monkeypatch.setattr(
        optimized.subprocess, "Popen", lambda *a, **k: started.append(popen(*a, **k)) or started[-1]
    )
    with pytest.raises(subprocess.TimeoutExpired):
        run_expendable(
            [*PYTHON, "import time; time.sleep(20)"],
            attempts=3,
            timeout=0.3,
            before_retry=pytest.fail,
        )
    (process,) = started
    assert process.poll() is not None and process.stdout.closed


def test_what_counts_as_killed():
    assert was_killed(-9) and was_killed(137)
    assert not any(was_killed(code) for code in (0, 1, 9, -15, -11, 143, 3221225477))
    if hasattr(signal, "SIGKILL"):
        assert was_killed(-signal.SIGKILL)


def test_wrong_arguments():
    with pytest.raises(ValueError, match="command"):
        spawn_expendable([])
    with pytest.raises(ValueError, match="shell"):
        spawn_expendable([*PYTHON, ""], shell=True)
    with pytest.raises(ValueError, match="attempts"):
        run_expendable([*PYTHON, ""], attempts=0)


def test_the_benchmark_finishes_the_killed_jobs():
    plain, expendable = SUITE.variants
    expected, result = plain.run(1), expendable.run((1, False))
    assert SUITE.equivalent(expected, result)
    assert expected.results == [None] and None not in result.results
