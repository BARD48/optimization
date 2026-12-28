import os
import subprocess
import sys
import threading

import pytest

from experiments.reliability.template_copy import TemplateStore, optimized
from experiments.reliability.template_copy.benchmark import SUITE


@pytest.fixture
def built():
    return []


@pytest.fixture
def build(built):
    def fill(folder):
        built.append(1)
        (folder / "settings").write_bytes(b"clean")
        (folder / "deep" / "empty").mkdir(parents=True)
        (folder / "deep" / "data").write_bytes(bytes(100))

    return fill


def content(folder):
    return {
        path.relative_to(folder).as_posix(): path.read_bytes() if path.is_file() else None
        for path in folder.rglob("*")
    }


CLEAN = {"settings": b"clean", "deep": None, "deep/empty": None, "deep/data": bytes(100)}


def test_every_job_gets_a_clean_private_copy_and_leaves_nothing(tmp_path, build, built):
    with TemplateStore(tmp_path, build, version="1") as store:
        places = []
        for _ in range(3):
            with store.copy() as folder:
                places.append(folder)
                assert content(folder) == CLEAN
                (folder / "settings").write_bytes(b"dirty")
                (folder / "deep" / "data").unlink()
                (folder / "new").write_bytes(b"trace")
            assert not folder.exists()
        assert len(set(places)) == 3 and len(built) == store.builds == 1
        assert content(store.template / "files") == CLEAN
    assert os.listdir(tmp_path / "jobs") == []


def test_the_template_is_reused_by_the_next_process(tmp_path, build, built):
    for _ in range(2):
        with TemplateStore(tmp_path, build, version="1") as store, store.copy() as folder:
            assert content(folder) == CLEAN
    assert len(built) == 1


def test_a_new_version_gets_a_template_of_its_own(tmp_path, build, built):
    for version in ("1", "2", "1", "2"):
        with TemplateStore(tmp_path, build, version=version) as store, store.copy():
            assert store.template.exists()
    assert len(built) == 2 and len(os.listdir(tmp_path / "templates")) == 2


def _damage_content(files):
    info = (files / "settings").stat()
    (files / "settings").write_bytes(b"dirty")  # the same size
    os.utime(files / "settings", ns=(info.st_atime_ns, info.st_mtime_ns))


DAMAGE = [
    _damage_content,
    lambda files: (files / "settings").unlink(),
    lambda files: (files / "extra").write_bytes(b""),
    lambda files: (files / "deep" / "empty").rmdir(),
    lambda files: (files.parent / "digests.json").write_bytes(b"{"),
    lambda files: (files.parent / "digests.json").unlink(),
]


@pytest.mark.parametrize("damage", DAMAGE)
def test_a_damaged_template_is_found_by_the_next_store_and_built_again(
    tmp_path, build, built, damage
):
    with TemplateStore(tmp_path, build, version="1") as store, store.copy():
        damage(store.template / "files")
    with TemplateStore(tmp_path, build, version="1") as store, store.copy() as folder:
        assert content(folder) == CLEAN and store.builds == 1
    assert len(built) == 2 and os.listdir(tmp_path / "jobs") == []


def test_a_template_changed_while_the_store_is_open_is_not_handed_out(tmp_path, build):
    with TemplateStore(tmp_path, build, version="1") as store:
        with store.copy():
            (store.template / "files" / "settings").write_bytes(b"changed by somebody")
        with store.copy() as folder:
            assert content(folder) == CLEAN
        assert store.builds == 2


def test_an_initialisation_that_fails_leaves_no_template(tmp_path, build):
    broken = [True]

    def sometimes(folder):
        build(folder)
        if broken[0]:
            raise RuntimeError("no network")

    with TemplateStore(tmp_path, sometimes, version="1") as store:
        with pytest.raises(RuntimeError, match="no network"), store.copy():
            pytest.fail("there is no template")
        assert os.listdir(tmp_path / "templates") == [] and store.builds == 0
        broken[0] = False
        with store.copy() as folder:
            assert content(folder) == CLEAN


def test_an_error_of_the_job_passes_and_the_copy_is_removed(tmp_path, build):
    with TemplateStore(tmp_path, build, version="1") as store:
        with pytest.raises(KeyError), store.copy() as folder:
            raise KeyError
        assert not folder.exists()


def test_a_template_with_links_is_refused(tmp_path):
    def build(folder):
        try:
            (folder / "link").symlink_to(tmp_path)
        except OSError:
            pytest.skip("links cannot be made here")

    with TemplateStore(tmp_path, build, version="1") as store:
        with pytest.raises(ValueError, match="links"), store.copy():
            pytest.fail("copies would share what the link points to")
        assert os.listdir(tmp_path / "templates") == []


def test_copies_of_a_killed_process_are_swept_and_those_of_a_living_one_stay(tmp_path, build):
    code = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "from experiments.reliability.template_copy import TemplateStore\n"
        "store = TemplateStore(sys.argv[1], lambda f: (f / 'x').write_bytes(b''), version='1')\n"
        "copy = store.copy()\n"
        "print(copy.__enter__().parent.name, flush=True)\n"
        "os._exit(1)\n"
    )
    with TemplateStore(tmp_path, build, version="2") as alive, alive.copy() as folder:
        done = subprocess.run(
            [sys.executable, "-c", code, str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))},
        )
        dead = tmp_path / "jobs" / done.stdout.strip()
        assert done.returncode == 1 and dead.is_dir() and len(os.listdir(dead)) == 1
        with TemplateStore(tmp_path, build, version="2"):
            assert not dead.exists() and not dead.with_suffix(".lock").exists()
            assert content(folder) == CLEAN
    assert os.listdir(tmp_path / "jobs") == []


def test_jobs_at_the_same_time_share_nothing(tmp_path, build, built):
    barrier, seen, errors = threading.Barrier(4, timeout=10), [], []

    def job(store, number):
        try:
            with store.copy() as folder:
                (folder / "settings").write_text(str(number))
                barrier.wait()  # all copies exist now
                seen.append((folder, (folder / "settings").read_text() == str(number)))
        except Exception as error:
            errors.append(error)

    # Two stores stand for two processes that start at the same moment.
    with (
        TemplateStore(tmp_path, build, version="1") as one,
        TemplateStore(tmp_path, build, version="1") as two,
    ):
        threads = [
            threading.Thread(target=job, args=(store, n), daemon=True)
            for n, store in enumerate((one, one, two, two))
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
            assert not thread.is_alive()
        assert errors == [] and len(set(seen)) == 4 and all(fine for _, fine in seen)
        assert len(built) <= 2 and one._is_sound()


def test_a_slower_builder_uses_the_template_of_the_faster_one(tmp_path, build):
    with TemplateStore(tmp_path, build, version="1") as fast:

        def slow_build(folder):
            build(folder)
            with fast.copy():  # finishes while this one is still at work
                assert fast.builds == 1

        with TemplateStore(tmp_path, slow_build, version="1") as slow, slow.copy() as folder:
            assert content(folder) == CLEAN
        with fast.copy():
            assert fast.builds == 1  # its template was not replaced


def test_a_claimed_name_that_was_swept_is_not_used(tmp_path, build, monkeypatch):
    answers = iter([False, True])
    locked = optimized._locked
    monkeypatch.setattr(optimized, "_locked", lambda file: next(answers) and locked(file))
    store = TemplateStore(tmp_path, build, version="1")
    monkeypatch.undo()
    with store, store.copy() as folder:
        assert content(folder) == CLEAN
    store.close()


def test_the_benchmark_initialises_once():
    load = SUITE.datasets["small"]()
    expected, result = (variant.run(load) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result)
    assert (expected.initialised, result.initialised) == (load.jobs, 1)
