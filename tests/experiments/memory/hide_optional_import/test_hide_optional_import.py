import importlib
import importlib.util
import sys
import threading

import pytest

from experiments.memory.hide_optional_import import (
    AlreadyLoaded,
    NotOptional,
    hidden_imports,
    optimized,
)
from experiments.memory.hide_optional_import.benchmark import SUITE

FILES = {
    "vp_heavy/__init__.py": "from vp_heavy import part",
    "vp_heavy/part.py": "VALUE = 1",
    "vp_other.py": "",
    "vp_guarded.py": "try:\n    import vp_heavy.part\n    FOUND = True\n"
    "except ImportError:\n    FOUND = False\n",
    "vp_asks_first.py": "from importlib.util import find_spec\nFOUND = bool(find_spec('vp_heavy'))",
    "vp_needs_it.py": "import vp_heavy",
    "vp_needs_part.py": "from vp_heavy.part import VALUE",
    "vp_broken.py": "import vp_does_not_exist",
}


@pytest.fixture(autouse=True)
def packages(tmp_path, monkeypatch):
    for name, code in FILES.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(code)
    monkeypatch.syspath_prepend(tmp_path)
    yield
    for name in [name for name in sys.modules if name.startswith("vp_")]:
        del sys.modules[name]
    assert not optimized._hidden


@pytest.mark.parametrize("library", ["vp_guarded", "vp_asks_first"])
def test_the_library_goes_on_without_the_package(library):
    with hidden_imports("vp_heavy", "vp_other"):
        module = importlib.import_module(library)
    assert module.FOUND is False
    assert not [name for name in sys.modules if name.startswith(("vp_heavy", "vp_other"))]


def test_afterwards_the_package_can_be_imported_and_the_library_stays_as_it_was():
    with hidden_imports("vp_heavy"):
        module = importlib.import_module("vp_guarded")
    assert importlib.import_module("vp_heavy").part.VALUE == 1
    assert importlib.import_module("vp_guarded") is module and module.FOUND is False


def test_it_is_undone_after_an_error():
    with pytest.raises(KeyError, match="in the block"), hidden_imports("vp_heavy"):
        raise KeyError("in the block")
    assert importlib.import_module("vp_guarded").FOUND is True


def test_a_loaded_package_is_refused_and_nothing_is_hidden():
    heavy = importlib.import_module("vp_heavy")
    with pytest.raises(AlreadyLoaded, match="vp_heavy"), hidden_imports("vp_other", "vp_heavy"):
        raise AssertionError("not reached")
    assert sys.modules["vp_heavy"] is heavy and "vp_other" not in sys.modules


@pytest.mark.parametrize("library", ["vp_needs_it", "vp_needs_part"])
def test_a_package_that_is_not_optional_is_named(library):
    with (
        pytest.raises(NotOptional, match="vp_heavy is hidden") as caught,
        hidden_imports("vp_heavy"),
    ):
        importlib.import_module(library)
    assert caught.value.name == "vp_heavy"
    assert isinstance(caught.value.__cause__, ModuleNotFoundError)
    assert library not in sys.modules
    importlib.import_module(library)


def test_another_missing_module_is_reported_as_itself():
    with pytest.raises(ModuleNotFoundError, match="vp_does_not_exist"), hidden_imports("vp_heavy"):
        importlib.import_module("vp_broken")


def test_a_package_that_is_not_installed_can_be_hidden_too():
    with hidden_imports("vp_never_there"):
        assert importlib.util.find_spec("vp_never_there") is None
    assert "vp_never_there" not in sys.modules


def test_nested_blocks_bring_the_name_back_after_the_last():
    with hidden_imports("vp_heavy"):
        with hidden_imports("vp_heavy", "vp_other"):
            pass
        assert importlib.import_module("vp_guarded").FOUND is False
        importlib.import_module("vp_other")
    assert importlib.import_module("vp_heavy")


def test_blocks_that_overlap_in_two_threads():
    inside, leave = threading.Event(), threading.Event()

    def other():
        with hidden_imports("vp_heavy"):
            inside.set()
            leave.wait(10)

    thread = threading.Thread(target=other)
    with hidden_imports("vp_heavy"):
        thread.start()
        assert inside.wait(10)
    try:  # this block has ended, the other one has not
        assert importlib.import_module("vp_guarded").FOUND is False
    finally:
        leave.set()
        thread.join(10)
    assert not thread.is_alive()
    assert importlib.import_module("vp_heavy")


def test_a_module_that_somebody_put_there_meanwhile_is_kept():
    stand_in = type(sys)("vp_heavy")
    with hidden_imports("vp_heavy"):
        sys.modules["vp_heavy"] = stand_in
    assert sys.modules["vp_heavy"] is stand_in


@pytest.mark.parametrize("names", [(), ("",), ("a.b",), ("vp_heavy", "with space")])
def test_wrong_names_are_refused(names):
    with pytest.raises(ValueError, match="top-level"), hidden_imports(*names):
        raise AssertionError("not reached")


def test_the_benchmark_loads_the_library_alone():
    data = SUITE.datasets["small"]()
    path = list(sys.path)
    outcomes = []
    for variant in SUITE.variants:
        folder = variant.setup(data)
        try:
            outcomes += [variant.run(folder), variant.run(folder)]
        finally:
            variant.teardown(folder)
    assert [outcome.modules_loaded for outcome in outcomes] == [5, 5, 1, 1]
    assert len({tuple(outcome.totals) for outcome in outcomes}) == 1
    assert sys.path == path
