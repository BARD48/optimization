import copy
import importlib
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import velopt
from velopt.memory.lazy_import import LazyModule, MissingModule, lazy_import
from velopt.memory.lazy_import.baseline import import_now


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A place for modules of the test's own, forgotten afterwards."""
    before = set(sys.modules)
    monkeypatch.syspath_prepend(tmp_path)
    yield tmp_path
    for name in set(sys.modules) - before:
        if name.startswith("made_up"):
            del sys.modules[name]


def test_a_fresh_process_loads_the_module_at_its_first_use_only():
    code = """
import sys
from velopt.memory.lazy_import.optimized import lazy_import
lazy = lazy_import("xml.dom.minidom")
steps = ["xml" in sys.modules]
lazy.require(); repr(lazy)
steps.append("xml" in sys.modules)
lazy.parseString("<a/>").unlink()
steps.append("xml.dom.minidom" in sys.modules)
print(steps)
"""
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTHONPATH": str(Path(velopt.__file__).parents[1])},
        check=False,
    )
    assert done.stdout.strip() == "[False, False, True]", done.stderr


def test_it_gives_the_module_its_own_objects(folder):
    (folder / "made_up_plain.py").write_text("value = [1]\ndef double(x): return 2 * x\n")
    lazy = lazy_import("made_up_plain")
    assert "made_up_plain" not in sys.modules and "not loaded" in repr(lazy)
    assert lazy.double(4) == 8
    module = sys.modules["made_up_plain"]
    assert lazy.value is module.value is import_now("made_up_plain").value
    assert "not loaded" not in repr(lazy)
    module.value = "patched"
    assert lazy.value == "patched"
    with pytest.raises(AttributeError, match="absent"):
        _ = lazy.absent
    with pytest.raises(AttributeError):
        lazy.value = 5


def test_a_missing_module_is_explained_at_its_first_use():
    lazy = lazy_import("made_up_absent", hint="pip install made-up")
    for use in (lazy.require, lambda: lazy.anything, lambda: lazy.anything):
        with pytest.raises(MissingModule, match=r"made_up_absent.*; pip install made-up") as caught:
            use()
        assert isinstance(caught.value, ImportError) and caught.value.name == "made_up_absent"
    with pytest.raises(ModuleNotFoundError, match="made_up_absent"):
        import_now("made_up_absent")


def test_it_can_be_installed_later(folder):
    lazy = lazy_import("made_up_late")
    with pytest.raises(MissingModule):
        _ = lazy.value
    (folder / "made_up_late.py").write_text("value = 1")
    importlib.invalidate_caches()
    lazy.require()
    assert lazy.value == 1


def test_a_missing_dependency_is_not_blamed_on_the_module(folder):
    (folder / "made_up_broken.py").write_text("import made_up_dependency")
    lazy = lazy_import("made_up_broken")
    lazy.require()
    with pytest.raises(ModuleNotFoundError, match="made_up_dependency") as caught:
        _ = lazy.value
    assert not isinstance(caught.value, MissingModule)


def test_require_looks_into_packages_without_running_them(folder):
    package = folder / "made_up_package" / "inner"
    package.mkdir(parents=True)
    (folder / "made_up_package" / "__init__.py").write_text("raise RuntimeError('I ran')")
    (package / "__init__.py").write_text("raise RuntimeError('I ran')")
    (package / "leaf.py").write_text("raise RuntimeError('I ran')")
    for name in ("made_up_package", "made_up_package.inner", "made_up_package.inner.leaf"):
        lazy_import(name).require()
    for name in ("made_up_package.nothing", "made_up_package.inner.leaf.deeper", "made_up_no.leaf"):
        with pytest.raises(MissingModule):
            lazy_import(name).require()
    assert not any(name.startswith("made_up") for name in sys.modules)
    with pytest.raises(RuntimeError, match="I ran"):
        _ = lazy_import("made_up_package.inner").value


def test_require_accepts_what_is_already_loaded(monkeypatch):
    lazy_import("os.path").require()
    monkeypatch.setitem(sys.modules, "made_up_blocked", None)
    with pytest.raises(MissingModule):
        lazy_import("made_up_blocked").require()


def test_threads_run_the_module_once(folder):
    (folder / "made_up_counted.py").write_text(
        "import sys, threading\n"
        "sys.modules['made_up_log'].append(threading.get_ident())\n"
        "value = object()\n"
    )
    sys.modules["made_up_log"] = log = []
    lazy, workers = lazy_import("made_up_counted"), 8
    together = threading.Barrier(workers, timeout=5)

    def use(_):
        together.wait()
        return lazy.value

    with ThreadPoolExecutor(workers) as threads:
        values = list(threads.map(use, range(workers), timeout=10))
    assert len(log) == 1 and len(set(map(id, values))) == 1


def test_copying_the_stand_in_does_not_load_the_module():
    lazy = lazy_import("made_up_absent", hint="hint")
    twin = copy.copy(lazy)
    assert isinstance(twin, LazyModule) and repr(twin) == repr(lazy)
    with pytest.raises(MissingModule, match="hint"):
        twin.require()


@pytest.mark.parametrize("name", ["", ".relative"])
def test_the_name_must_be_absolute(name):
    with pytest.raises(ValueError, match="absolute"):
        lazy_import(name)
