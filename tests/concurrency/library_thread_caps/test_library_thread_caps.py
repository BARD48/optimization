import os
import subprocess
import sys
import warnings

import pytest

from velopt.concurrency.library_thread_caps import (
    baseline,
    child_environment,
    thread_caps,
    usable_cores,
)
from velopt.concurrency.library_thread_caps.optimized import FOLLOWERS, GENERAL, OTHERS

ALL = {GENERAL, *FOLLOWERS, *OTHERS}


@pytest.mark.parametrize(
    ("processes", "cores", "threads"), [(1, 8, 8), (2, 8, 4), (3, 8, 2), (8, 8, 1), (9, 8, 1)]
)
def test_the_cores_are_divided(processes, cores, threads):
    base = {"PATH": "x"}
    environment = child_environment(processes, cores=cores, base=base)
    assert environment == {"PATH": "x"} | dict.fromkeys(ALL, str(threads))
    assert base == {"PATH": "x"}
    assert baseline.child_environment(processes, cores=cores, base=base) == base


def test_a_value_of_the_user_wins():
    environment = child_environment(4, cores=16, base={"MKL_NUM_THREADS": "9"})
    assert environment == dict.fromkeys(ALL, "4") | {"MKL_NUM_THREADS": "9"}


def test_the_general_value_of_the_user_is_not_overruled_by_a_special_one():
    environment = child_environment(4, cores=16, base={GENERAL: "9"})
    assert environment == {GENERAL: "9"} | dict.fromkeys(OTHERS, "4")


def test_the_block_sets_and_restores():
    environ = {"PATH": "x", "RAYON_NUM_THREADS": "3"}
    with thread_caps(2, cores=8, environ=environ, libraries=()) as caps:
        assert environ == {"PATH": "x"} | dict.fromkeys(ALL, "4") | {"RAYON_NUM_THREADS": "3"}
        assert caps.threads == 4 and set(caps.applied) == ALL - {"RAYON_NUM_THREADS"}
        assert caps.kept == {"RAYON_NUM_THREADS": "3"} and caps.too_late == ()
    assert environ == {"PATH": "x", "RAYON_NUM_THREADS": "3"}


def test_it_restores_after_an_error_and_respects_changes_made_meanwhile():
    environ = {}
    with (
        pytest.raises(ImportError),
        thread_caps(2, cores=8, environ=environ, libraries=()),
    ):
        environ["MKL_NUM_THREADS"] = "1"
        del environ["BLIS_NUM_THREADS"]
        raise ImportError
    assert environ == {"MKL_NUM_THREADS": "1"}


def test_blocks_inside_each_other_keep_the_outer_value():
    environ = {}
    with (
        thread_caps(1, cores=8, environ=environ, libraries=()),
        thread_caps(8, cores=8, environ=environ, libraries=()) as inner,
    ):
        assert set(environ.values()) == {"8"} and inner.applied == ()
        assert set(inner.kept) == ALL
    assert environ == {}


def test_too_late_is_reported():
    assert "json" in sys.modules
    with (
        pytest.warns(RuntimeWarning, match="json") as caught,
        thread_caps(cores=4, environ={}, libraries=("json", "not_imported")) as caps,
    ):
        assert caps.too_late == ("json",)
    assert caught[0].filename == __file__


def test_in_time_there_is_no_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with thread_caps(cores=4, environ={}, libraries=("not_imported",)) as caps:
            assert caps.too_late == ()


def test_the_real_environment_and_a_real_child(monkeypatch):
    for name in ALL:
        monkeypatch.delenv(name, raising=False)
    code = f"import os; print(sorted({{os.environ.get(n) for n in {sorted(ALL)!r}}}, key=str))"

    def child(environment=None):
        done = subprocess.run(
            [sys.executable, "-c", code],
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return done.stdout.strip()

    assert child(child_environment(2, cores=6)) == "['3']"
    with thread_caps(3, cores=6, libraries=()):
        assert child() == "['2']"  # inherited
    assert not ALL & set(os.environ)


@pytest.fixture
def many_cores(monkeypatch):
    monkeypatch.setattr(os, "process_cpu_count", lambda: 64, raising=False)


@pytest.mark.parametrize(
    ("content", "cores"),
    [
        ("200000 100000\n", 2),
        ("250000 100000\n", 3),
        ("10000 100000\n", 1),
        ("9900000 100000\n", 64),
        ("max 100000\n", 64),
        ("", 64),
        ("something else entirely\n", 64),
        ("5 0\n", 64),
    ],
)
def test_the_quota_of_a_container(tmp_path, many_cores, content, cores):
    (tmp_path / "cpu.max").write_text(content)
    assert usable_cores(cgroup=tmp_path) == cores


@pytest.mark.parametrize(("quota", "cores"), [("150000\n", 2), ("-1\n", 64)])
def test_the_older_files(tmp_path, many_cores, quota, cores):
    (tmp_path / "cpu").mkdir()
    (tmp_path / "cpu" / "cpu.cfs_quota_us").write_text(quota)
    (tmp_path / "cpu" / "cpu.cfs_period_us").write_text("100000\n")
    assert usable_cores(cgroup=tmp_path) == cores


def test_without_any_files_the_cores_of_the_process_count(tmp_path, monkeypatch):
    assert 1 <= usable_cores(cgroup=tmp_path) <= (os.cpu_count() or 1)
    monkeypatch.delattr(os, "process_cpu_count", raising=False)
    monkeypatch.delattr(os, "sched_getaffinity", raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: None)
    assert usable_cores(cgroup=tmp_path) == 1


@pytest.mark.parametrize("arguments", [(0, 4), (-1, 4), (1, 0)])
def test_wrong_arguments(arguments):
    processes, cores = arguments
    with pytest.raises(ValueError, match="at least 1"):
        child_environment(processes, cores=cores)
    with pytest.raises(ValueError, match="at least 1"), thread_caps(processes, cores=cores):
        pass
