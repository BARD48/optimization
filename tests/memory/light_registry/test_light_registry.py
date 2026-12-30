import importlib
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.memory.light_registry import Plugin, PluginError, Registry, UnknownPlugin
from velopt.memory.light_registry.baseline import EagerRegistry


@pytest.fixture
def plugins(tmp_path, monkeypatch):
    """Three plugin modules on disk, none of them loaded."""
    before = set(sys.modules)
    monkeypatch.syspath_prepend(tmp_path)
    for name in ("one", "two"):
        (tmp_path / f"made_up_{name}.py").write_text(
            f"class Step:\n    name = {name!r}\n    class Inner:\n        depth = 2\n"
        )
    (tmp_path / "made_up_broken.py").write_text("raise OSError('no licence file')")
    yield tmp_path
    for name in set(sys.modules) - before:
        if name.startswith("made_up"):
            del sys.modules[name]


def loaded():
    return sorted(name for name in sys.modules if name.startswith("made_up"))


def registry():
    return Registry(
        Plugin("two", "made_up_two:Step", "the second"),
        Plugin("one", "made_up_one:Step", "the first"),
        Plugin("broken", "made_up_broken:Step"),
    )


def test_listing_and_describing_load_nothing(plugins):
    steps = registry()
    assert [plugin.name for plugin in steps] == ["two", "one", "broken"]
    assert steps.describe("one") == Plugin("one", "made_up_one:Step", "the first")
    assert len(steps) == 3 and "one" in steps and "three" not in steps
    assert loaded() == []


def test_only_the_plugin_asked_for_is_loaded_and_once(plugins):
    steps = registry()
    step = steps.load("one")
    assert step.name == "one" and loaded() == ["made_up_one"]
    del sys.modules["made_up_one"]
    assert steps.load("one") is step and loaded() == []


def test_it_gives_the_same_objects_as_the_eager_registry(plugins):
    entries = [Plugin("one", "made_up_one:Step"), Plugin("two", "made_up_two:Step")]
    light, eager = Registry(*entries), EagerRegistry(*entries)
    assert list(light) == list(eager)
    assert all(light.load(entry.name) is eager.load(entry.name) for entry in entries)
    assert loaded() == ["made_up_one", "made_up_two"]


def test_an_attribute_of_a_class_can_be_the_target(plugins):
    assert Registry(Plugin("inner", "made_up_one:Step.Inner")).load("inner").depth == 2


def test_an_unknown_name_lists_the_known_ones():
    for ask in ("load", "describe"):
        with pytest.raises(UnknownPlugin, match="'three'; known: broken, one, two"):
            getattr(registry(), ask)("three")
    with pytest.raises(UnknownPlugin, match="known: none"):
        Registry().load("x")


def test_a_failing_plugin_is_named_with_its_cause(plugins):
    steps = registry()
    with pytest.raises(PluginError, match=r"'broken'.*made_up_broken:Step.*no licence") as caught:
        steps.load("broken")
    assert isinstance(caught.value.__cause__, OSError)


def test_a_failure_is_not_remembered(plugins):
    steps = registry()
    with pytest.raises(PluginError):
        steps.load("broken")
    (plugins / "made_up_broken.py").write_text("class Step:\n    name = 'repaired at last'\n")
    importlib.invalidate_caches()
    assert steps.load("broken").name == "repaired at last"


def test_verify_finds_every_broken_reference(plugins):
    steps = registry()
    steps.add("renamed", "made_up_one:OldName")
    steps.add("moved", "made_up_nowhere:Step")
    problems = steps.verify()
    assert len(problems) == 3
    for problem, name in zip(problems, ("broken", "renamed", "moved"), strict=True):
        assert repr(name) in problem
    assert Registry(Plugin("one", "made_up_one:Step")).verify() == []


@pytest.mark.parametrize(
    "target", ["", "module", "module:", ":name", "module:a b", "a..b:c", ".rel:c", "a:b:c"]
)
def test_a_malformed_target_is_refused_at_once(target):
    with pytest.raises(ValueError, match=r"package\.module:attribute"):
        Registry().add("x", target)


def test_a_name_is_registered_once():
    steps = registry()
    with pytest.raises(ValueError, match="made_up_one:Step"):
        steps.add("one", "made_up_two:Step")
    assert steps.describe("one").target == "made_up_one:Step"


def test_threads_get_one_object(plugins):
    steps, workers = registry(), 8
    together = threading.Barrier(workers, timeout=5)

    def use(_):
        together.wait()
        return steps.load("one")

    with ThreadPoolExecutor(workers) as threads:
        assert len(set(threads.map(use, range(workers), timeout=10))) == 1
