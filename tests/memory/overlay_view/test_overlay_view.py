import copy
import json
import pickle
import random
from collections import ChainMap, OrderedDict, defaultdict
from types import MappingProxyType

import pytest

from velopt.memory.overlay_view import Overlay
from velopt.memory.overlay_view.baseline import merged

BASE = {"a": 1, "b": {"x": 1, "y": {"p": 1, "q": 2}}, "c": [1, 2], "n": None}
OVERRIDE = {"b": {"y": {"q": 3}, "z": 4}, "a": None, "d": {"new": 1}}


def tree(pick, depth=3):
    """Random settings with few different names, so that overrides meet often."""
    values = [0, 1, None, "", "text", [1, 2], (), False]
    return {
        name: tree(pick, depth - 1) if depth and pick.random() < 0.5 else pick.choice(values)
        for name in pick.sample("abcdefg", pick.randint(0, 6))
    }


def same(view, expected):
    """Every way of reading gives what the merged copy gives, at every depth."""
    assert len(view) == len(expected) and bool(view) == bool(expected)
    assert list(view) == list(expected) == list(view.keys())
    assert view == expected and expected == view
    assert list(view.values()) == list(expected.values())
    assert list(view.items()) == list(expected.items())
    for key in [*expected, "missing", None, 5]:
        assert (key in view) == (key in expected)
        assert view.get(key, "default") == expected.get(key, "default")
    for key, value in expected.items():
        assert view[key] == value
        if isinstance(value, dict):
            same(view[key], value)
        else:
            assert view[key] is value


@pytest.mark.parametrize("nested", [False, True])
def test_it_reads_like_the_merged_copy(nested):
    pick = random.Random(1)
    same(Overlay(BASE, OVERRIDE, nested=nested), merged(BASE, OVERRIDE, nested=nested))
    for _ in range(60):
        base, override = tree(pick), tree(pick)
        before = copy.deepcopy((base, override))
        view = Overlay(base, override, nested=nested)
        expected = merged(base, override, nested=nested)
        same(view, expected)
        assert view.to_dict() == expected and (base, override) == before
        if not nested:
            assert expected == {**base, **override}


@pytest.mark.parametrize("nested", [False, True])
def test_views_can_be_stacked(nested):
    pick = random.Random(2)
    for _ in range(25):
        first, second, third = tree(pick), tree(pick), tree(pick)
        view = Overlay(Overlay(first, second, nested=nested), third, nested=nested)
        expected = merged(merged(first, second, nested=nested), third, nested=nested)
        same(view, expected)


def test_nested_overrides_replace_or_are_laid_over():
    assert Overlay(BASE, OVERRIDE)["b"] == {"y": {"q": 3}, "z": 4}
    view = Overlay(BASE, OVERRIDE, nested=True)
    assert view["b"] == {"x": 1, "y": {"p": 1, "q": 3}, "z": 4}
    assert view["a"] is None and view["n"] is None and view["d"]["new"] == 1
    replaced = Overlay({"a": {"x": 1}, "b": 1}, {"a": 5, "b": {"x": 1}}, nested=True)
    assert replaced == {"a": 5, "b": {"x": 1}}


def test_nothing_can_be_written_at_any_depth():
    view = Overlay(BASE, OVERRIDE, nested=True)
    for part in (view, view["b"], view["b"]["y"], view["d"], Overlay(BASE, {})["b"]["y"]):
        with pytest.raises(TypeError):
            part["x"] = 1
        with pytest.raises(TypeError):
            del part["x"]
        for method in ("update", "pop", "clear", "setdefault", "popitem"):
            assert not hasattr(part, method)
        with pytest.raises(AttributeError):
            part.extra = 1


def test_later_changes_are_visible_and_a_copy_is_not_affected():
    base, override = {"a": 1, "in": {"x": 1}}, {}
    view = Overlay(base, override, nested=True)
    inner, taken = view["in"], view.to_dict()
    base["b"], base["in"]["y"], override["a"] = 2, 2, 9
    assert view == {"a": 9, "in": {"x": 1, "y": 2}, "b": 2} and len(view) == 3
    assert inner == {"x": 1, "y": 2}
    assert taken == {"a": 1, "in": {"x": 1}}
    taken["in"]["x"] = 5
    assert base["in"]["x"] == 1


def test_a_missing_key_leaves_no_trace_in_a_defaultdict():
    base, override = defaultdict(list, a=[1]), defaultdict(dict)
    view = Overlay(base, override, nested=True)
    assert "b" not in view and view.get("b") is None
    with pytest.raises(KeyError, match="b"):
        view["b"]
    assert view["a"] == [1] and dict(base) == {"a": [1]} and dict(override) == {}


def test_any_kind_of_mapping_can_be_used():
    parts = [OrderedDict, MappingProxyType, ChainMap, lambda m: Overlay(m, {})]
    for outer in parts:
        for inner in parts:
            view = Overlay(
                outer({"a": inner({"x": 1, "y": 2})}), outer({"a": {"y": 3}}), nested=True
            )
            assert view == {"a": {"x": 1, "y": 3}} and type(view.to_dict()["a"]) is dict


def test_empty_sides():
    assert Overlay({}, {}) == {} and len(Overlay({}, {})) == 0 and not Overlay({}, {})
    assert Overlay({}, {"a": 1}) == {"a": 1} == Overlay({"a": 1}, {})
    assert Overlay({"a": {"x": 1}}, {"a": {}}, nested=True) == {"a": {"x": 1}}
    assert Overlay({"a": {"x": 1}}, {"a": {}}) == {"a": {}}


def test_reading_one_setting_looks_at_no_other():
    class Counting(dict):
        looked = 0

        def __getitem__(self, key):
            type(self).looked += 1
            return super().__getitem__(key)

        def __iter__(self):
            raise AssertionError("walked through all settings")

    view = Overlay(Counting({number: number for number in range(1000)}), {5: "five"})
    assert view[5] == "five" and view[6] == 6 and 7 in view and len(view) == 1000
    assert Counting.looked == 1


def test_the_text_form_shows_no_values():
    view = Overlay({"password": "hunter2", "b": 1}, {"token": "s3cret"})
    assert repr(view) == str(view) == "<Overlay of 3 entries, 1 overridden>"


def test_for_code_that_needs_a_dictionary():
    view = Overlay(BASE, OVERRIDE, nested=True)
    assert json.loads(json.dumps(view.to_dict())) == merged(BASE, OVERRIDE, nested=True)
    assert pickle.loads(pickle.dumps(view)) == view == copy.deepcopy(view)
    assert {**view} == view


@pytest.mark.parametrize("sides", [(None, {}), ({}, None), ([("a", 1)], {})])
def test_other_things_than_mappings_are_refused(sides):
    with pytest.raises(TypeError, match="must be mappings"):
        Overlay(*sides)


def test_an_unhashable_key_is_an_error_as_in_a_dictionary():
    with pytest.raises(TypeError):
        Overlay({"a": 1}, {})[[]]
