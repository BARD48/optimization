import io
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from velopt.reliability.fail_first_guard import (
    Check,
    CheckFailed,
    check_startup,
    exit_unless_ready,
)


def raises(error):
    def run():
        raise error

    return run


def fine():
    return None


def test_all_checks_run_in_order_and_all_problems_are_shown():
    order = []

    def step(name, error=None):
        def run():
            order.append(name)
            if error:
                raise error

        return Check(name, run)

    checks = [
        step("a", CheckFailed("no a")),
        step("b"),
        step("c", KeyError("x")),
        step("d", CheckFailed()),
        step("e"),
    ]
    report = check_startup(checks)
    assert order == ["a", "b", "c", "d", "e"]
    assert [f.name for f in report.findings] == order
    assert [f.name for f in report.problems] == ["a", "c", "d"]
    assert [bool(f.problem) for f in report.findings] == [True, False, True, True, False]
    assert not report.ready
    assert "[ FAILED ] a: no a" in str(report) and "[   ok   ] b" in str(report)


def test_each_check_has_a_time_limit_of_its_own():
    release, ran = threading.Event(), []
    checks = [
        Check("hangs", release.wait, timeout=0.02),
        Check("next", lambda: ran.append(1)),
    ]
    try:
        report = check_startup(checks)
        assert [f.name for f in report.problems] == ["hangs"]
        assert report.problems[0].problem == "no answer within 0.02 s" and ran == [1]
        assert "hangs" not in {t.name for t in threading.enumerate() if not t.daemon}
    finally:
        release.set()


def test_optional_checks_degrade_and_the_program_starts():
    output = io.StringIO()
    checks = [Check("db", fine), Check("mail", raises(OSError()), required=False, hint="later")]
    report = exit_unless_ready(checks, output=output)
    assert report.ready and [f.name for f in report.degraded] == ["mail"]
    assert "[degraded] mail: raised OSError" in output.getvalue() and "later" in output.getvalue()


def test_nothing_is_printed_when_all_is_well():
    output = io.StringIO()
    assert exit_unless_ready([Check("db", fine)], output=output).ready
    assert exit_unless_ready([], output=output).findings == ()
    assert output.getvalue() == ""


@pytest.mark.parametrize("status", [1, 78])
def test_a_required_failure_ends_with_the_status(status):
    output = io.StringIO()
    with pytest.raises(SystemExit) as end:
        exit_unless_ready([Check("db", raises(CheckFailed("gone")))], status=status, output=output)
    assert end.value.code == status and "gone" in output.getvalue()


@pytest.mark.slow
def test_a_real_process_ends_with_the_status_and_does_not_wait_for_a_hanging_check():
    code = (
        "import threading\n"
        "from velopt.reliability.fail_first_guard import Check, exit_unless_ready\n"
        "exit_unless_ready([Check('hangs', threading.Event().wait, timeout=0.05)])\n"
        "print('started')\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).parents[3] / "src")},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert done.returncode == 1 and done.stdout == "" and "hangs: no answer" in done.stderr


@pytest.mark.parametrize("error", [SystemExit(0), KeyboardInterrupt(), MemoryError(), ValueError()])
def test_whatever_a_check_raises_is_its_failure(error):
    report = check_startup([Check("odd", raises(error)), Check("after", fine)])
    assert [f.name for f in report.problems] == ["odd"]
    assert type(error).__name__ in report.problems[0].problem


def test_false_is_a_failure_and_other_values_are_not():
    checks = [Check(repr(value), lambda value=value: value) for value in (False, None, 0, "")]
    report = check_startup(checks)
    assert [f.name for f in report.problems] == ["False"]


def test_secrets_are_never_shown():
    secrets = ["hunter2", "hunter2-longer", ""]
    checks = [
        Check("driver", raises(ConnectionError("postgres://user:hunter2@db"))),
        Check("own text", raises(CheckFailed("tried hunter2-longer and hunter2"))),
        Check("name hunter2", raises(CheckFailed("x")), hint="set KEY=hunter2"),
    ]
    output = io.StringIO()
    with pytest.raises(SystemExit):
        exit_unless_ready(checks, secrets=secrets, output=output)
    for text in (output.getvalue(), repr(check_startup(checks, secrets=secrets))):
        assert "hunter2" not in text and "longer" not in text and "postgres" not in text
        assert "tried *** and ***" in text and "KEY=***" in text


def test_wrong_descriptions_are_refused():
    with pytest.raises(ValueError, match="name"):
        check_startup([Check("a", fine), Check("a", fine)])
    with pytest.raises(ValueError):
        Check("", fine)
    with pytest.raises(ValueError):
        Check("a", fine, timeout=0)
    with pytest.raises(ValueError, match="status"):
        exit_unless_ready([], status=0)
