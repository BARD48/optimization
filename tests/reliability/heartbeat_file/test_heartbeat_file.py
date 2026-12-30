import inspect
import os
import threading
from pathlib import Path

import pytest

from velopt.reliability.heartbeat_file import (
    BEAT_EVERY,
    MAX_AGE,
    beat,
    benchmark,
    is_alive,
    optimized,
    shell_check,
)

NO_SHELL = benchmark.no_shell()


def at(path, moment):
    path.touch()
    os.utime(path, (moment, moment))


@pytest.mark.parametrize(
    ("age", "alive"), [(0, True), (30, True), (30.5, False), (1e9, False), (-5, True), (-6, False)]
)
def test_the_age_decides_in_both_directions(tmp_path, age, alive):
    path = tmp_path / "beat"
    at(path, 2_000_000)
    assert is_alive(path, max_age=30, tolerance=5, clock=lambda: 2_000_000 + age) is alive


def test_what_cannot_be_read_is_not_alive(tmp_path):
    assert not is_alive(tmp_path / "missing")
    assert not is_alive(tmp_path / "no folder" / "missing")
    (tmp_path / "file").touch()
    assert not is_alive(tmp_path / "file" / "not a folder")


def test_a_beat_creates_the_file_and_renews_an_old_one(tmp_path):
    path = tmp_path / "beat"
    beat(path)
    assert is_alive(path)
    for wrong in (1.0, 4e9):  # long ago, and far in the future
        at(path, wrong)
        assert not is_alive(path)
        beat(str(path))
        assert is_alive(path)


def test_content_is_kept(tmp_path):
    path = tmp_path / "beat"
    path.write_text("process 42")
    beat(path)
    assert path.read_text() == "process 42"


def test_beats_from_many_threads(tmp_path):
    path, errors, barrier = tmp_path / "beat", [], threading.Barrier(8, timeout=5)

    def work():
        try:
            barrier.wait()
            for _ in range(20):
                beat(path)
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, daemon=True) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()
    assert errors == [] and is_alive(path)


def test_a_missing_folder_is_an_error_of_the_writer(tmp_path):
    with pytest.raises(FileNotFoundError):
        beat(tmp_path / "missing" / "beat")


def test_nothing_beats_on_its_own(tmp_path):
    """The file must stop changing when the loop stops, so there is no helper thread."""
    before = threading.active_count()
    beat(tmp_path / "beat")
    assert threading.active_count() == before


def test_writer_checker_shell_and_readme_agree():
    # Two beats may be lost before the loop is given up.
    assert MAX_AGE >= 3 * BEAT_EVERY
    for check in (is_alive, shell_check):
        assert inspect.signature(check).parameters["max_age"].default == MAX_AGE
        assert inspect.signature(check).parameters["tolerance"].default == optimized.TOLERANCE
    line = shell_check("/tmp/worker.beat")
    assert f'"$age" -le {MAX_AGE:.0f} ]' in line
    readme = Path(optimized.__file__).with_name("README.md").read_text(encoding="utf-8")
    assert f"```sh\n{line}\n```" in readme


@pytest.mark.skipif(NO_SHELL is not None, reason=str(NO_SHELL))
def test_the_shell_line_gives_the_same_verdict(tmp_path):
    folder = tmp_path / "it's a folder"
    folder.mkdir()
    ages = [0, 2 * benchmark.HOUR, -benchmark.HOUR, None]
    for number, age in enumerate(ages):
        path = folder / f"{number}.beat"
        if age is not None:
            beat(path)
            at(path, path.stat().st_mtime - age)
        expected = is_alive(path, max_age=benchmark.HOUR)
        assert expected is (age == 0)
        assert benchmark.in_shell(path) is expected


def test_limits_the_shell_cannot_express():
    with pytest.raises(ValueError):
        shell_check("x", max_age=0.5)
    with pytest.raises(ValueError):
        shell_check("x", tolerance=-1)


def test_the_benchmark_agrees_on_every_kind_of_file():
    ages = benchmark.SUITE.datasets["large"]()
    looks = benchmark.SUITE.variants[1]
    paths = looks.setup(ages)
    try:
        assert looks.run(paths) == [True, False, False, False]
        assert benchmark.SUITE.variants[0].run(paths[:1]) == [True]
    finally:
        looks.teardown(paths)
