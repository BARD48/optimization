import importlib
import json
import sys

import pytest

from velopt.caching.absent_module import baseline, optional_import, remember_absent

MISSING = "velopt_test_missing_module"


class Counter:
    """First in ``sys.meta_path``: writes down every search and finds nothing."""

    def __init__(self):
        self.searched = []

    def find_spec(self, name, path=None, target=None):
        self.searched.append(name)


@pytest.fixture
def searches():
    counter = Counter()
    before = dict(sys.modules)
    sys.meta_path.insert(0, counter)
    yield counter.searched
    sys.meta_path.remove(counter)
    for name in set(sys.modules) - set(before):
        if name.startswith("velopt_test"):
            del sys.modules[name]


@pytest.fixture
def modules(tmp_path, monkeypatch, searches):
    """Real files to import: a package, a plain module and three broken ones."""
    package = tmp_path / "velopt_test_package"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "inner.py").write_text("value = 1")
    (tmp_path / "velopt_test_plain.py").write_text("value = 2")
    (tmp_path / "velopt_test_needs.py").write_text("import velopt_test_other_missing")
    (tmp_path / "velopt_test_fails.py").write_text("raise ImportError('wrong version')")
    monkeypatch.syspath_prepend(str(tmp_path))
    return tmp_path


def fails(name, get=optional_import):
    with pytest.raises(ModuleNotFoundError) as caught:
        get(name)
    return caught.value


def test_a_missing_module_is_searched_once_and_fails_alike(searches):
    first, later = fails(MISSING), [fails(MISSING) for _ in range(5)]
    assert searches.count(MISSING) <= 2  # the import itself and the check
    assert {type(error) for error in later} == {type(first)}
    assert {error.name for error in (first, *later)} == {MISSING}


def test_the_usual_way_searches_each_time(searches):
    for _ in range(5):
        fails(MISSING, baseline.optional_import)
    assert searches.count(MISSING) == 5


def test_plain_import_statements_profit_too(searches):
    undo = remember_absent(MISSING)
    searches.clear()
    for _ in range(3):
        with pytest.raises(ImportError):
            import velopt_test_missing_module  # noqa: F401
        with pytest.raises(ImportError):
            from velopt_test_missing_module import anything  # noqa: F401
    assert searches == []
    undo()
    fails(MISSING, importlib.import_module)
    assert searches == [MISSING]


def test_an_installed_module_is_left_alone(modules, searches):
    undo = remember_absent("json", "velopt_test_plain", "velopt_test_package.inner")
    assert "velopt_test_plain" not in sys.modules  # it was looked up, not run
    assert optional_import("json") is json
    assert optional_import("velopt_test_plain").value == 2
    assert optional_import("velopt_test_package.inner").value == 1
    undo()
    assert sys.modules["json"] is json and sys.modules["velopt_test_plain"].value == 2


@pytest.mark.parametrize(
    "name", ["velopt_test_package.no", "velopt_test_package.inner.no", "velopt_test_plain.no"]
)
def test_a_missing_name_inside_something_that_exists(modules, searches, name):
    assert fails(name).name == name
    searches.clear()
    assert fails(name).name == name
    assert searches == []
    assert optional_import("velopt_test_package.inner").value == 1


def test_a_missing_parent_covers_its_children(searches):
    fails(f"{MISSING}.child")
    searches.clear()
    for name in (MISSING, f"{MISSING}.child", f"{MISSING}.other"):
        fails(name)
    assert searches == []


@pytest.mark.parametrize("name", ["velopt_test_needs", "velopt_test_fails"])
def test_a_broken_module_is_not_absent(modules, name):
    for _ in range(2):
        with pytest.raises(ImportError) as caught:
            optional_import(name)
        assert name not in sys.modules
        assert caught.value.name != name
    remember_absent(name, f"{name}.child")
    assert name not in sys.modules and f"{name}.child" not in sys.modules


def test_undo_makes_a_module_that_was_added_later_visible(modules):
    undo = remember_absent("velopt_test_late")
    (modules / "velopt_test_late.py").write_text("value = 3")
    importlib.invalidate_caches()
    fails("velopt_test_late")
    undo()
    assert optional_import("velopt_test_late").value == 3
    undo()
    assert optional_import("velopt_test_late").value == 3


def test_a_second_record_does_not_take_over_the_first(searches):
    undo_first = remember_absent(MISSING)
    undo_second = remember_absent(MISSING)
    undo_second()
    assert sys.modules[MISSING] is None
    undo_first()
    assert MISSING not in sys.modules


@pytest.mark.parametrize("name", ["", ".a", "a..b", "a."])
def test_a_name_that_is_not_one_is_refused(name):
    with pytest.raises(ValueError, match="not a full module name"):
        remember_absent(name)


def test_nothing_to_remember():
    before = dict(sys.modules)
    remember_absent()()
    assert dict(sys.modules) == before
