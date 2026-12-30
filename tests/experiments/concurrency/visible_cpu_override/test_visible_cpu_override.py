import os
import subprocess
import sys

import pytest

from experiments.concurrency.visible_cpu_override import override_visible_cpus, processor_quota
from experiments.concurrency.visible_cpu_override.benchmark import serve_burst
from experiments.concurrency.visible_cpu_override.optimized import VARIABLES


def test_every_variable_is_set_and_nothing_else_changes():
    before = {"PATH": "/usr/bin", "LANG": "C"}
    after = override_visible_cpus(3, before)
    assert before == {"PATH": "/usr/bin", "LANG": "C"}
    assert after == before | dict.fromkeys(VARIABLES, "3")


def test_a_choice_that_was_made_already_wins():
    after = override_visible_cpus(3, {"OMP_NUM_THREADS": "1"})
    assert after["OMP_NUM_THREADS"] == "1" and after["GOMAXPROCS"] == "3"


def test_the_own_environment_is_the_default_and_stays_as_it_is():
    before = dict(os.environ)
    after = override_visible_cpus(2)
    assert dict(os.environ) == before
    assert all(after[name] == before.get(name, "2") for name in VARIABLES)


@pytest.mark.parametrize(
    ("text", "quota"),
    [
        ("200000 100000\n", 2.0),
        ("50000 100000\n", 0.5),
        ("max 100000\n", None),
        ("max\n", None),
        ("", None),
        ("1 0", None),
    ],
)
def test_the_quota_of_version_2(tmp_path, text, quota):
    (tmp_path / "cpu.max").write_text(text)
    assert processor_quota(tmp_path) == quota


@pytest.mark.parametrize(("text", "quota"), [("150000\n", 1.5), ("-1\n", None), ("x", None)])
def test_the_quota_of_version_1(tmp_path, text, quota):
    (tmp_path / "cpu").mkdir()
    (tmp_path / "cpu" / "cpu.cfs_quota_us").write_text(text)
    assert processor_quota(tmp_path) is None  # the period is missing
    (tmp_path / "cpu" / "cpu.cfs_period_us").write_text("100000\n")
    assert processor_quota(tmp_path) == quota


def test_no_quota_at_all(tmp_path, monkeypatch):
    assert processor_quota(tmp_path / "missing") is None
    module = sys.modules[processor_quota.__module__]
    monkeypatch.setattr(module, "processor_quota", lambda: None)
    assert override_visible_cpus(environment={"A": "1"}) == {"A": "1"}
    monkeypatch.setattr(module, "processor_quota", lambda: 1.2)
    assert override_visible_cpus(environment={})["GOMAXPROCS"] == "2"


@pytest.mark.skipif(sys.version_info < (3, 13), reason="older versions ignore PYTHON_CPU_COUNT")
def test_a_python_child_believes_it():
    done = subprocess.run(
        [sys.executable, "-c", "import os; print(os.cpu_count(), os.process_cpu_count())"],
        env=override_visible_cpus(3),
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert done.stdout.split() == ["3", "3"]


def test_the_same_answers_with_fewer_threads_and_more_waiting():
    host = serve_burst(60, {})
    container = serve_burst(60, override_visible_cpus(2, {}))
    assert host.answers == container.answers == [number * number for number in range(60)]
    assert (host.threads, container.threads) == (32, 6)
    assert (host.peak_waiting, container.peak_waiting) == (60 - 32, 60 - 6)
    assert serve_burst(3, {}).peak_waiting == 0


@pytest.mark.parametrize("count", [0, -2])
def test_wrong_arguments(count):
    with pytest.raises(ValueError, match="count"):
        override_visible_cpus(count, {})
