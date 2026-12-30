import json
import threading

import pytest

from velopt.caching.immutable_versions import VersionConflict, VersionedCache, freeze, thaw
from velopt.caching.immutable_versions.baseline import ExpandedEachTime

TEXT = '{"a": [1, {"b": [2, 3]}], "c": null}'


class Expander:
    def __init__(self):
        self.calls = []
        self.last = None

    def __call__(self, content):
        self.calls.append(content)
        self.last = json.loads(content)
        return self.last


def test_a_published_version_is_expanded_once_and_shared():
    expand = Expander()
    cache = VersionedCache(expand)
    first = cache.get("doc", 1, TEXT, published=True)
    assert thaw(first) == json.loads(TEXT)
    assert cache.get("doc", 1, TEXT, published=True) is first
    assert len(expand.calls) == 1


def test_names_and_versions_are_separate():
    expand = Expander()
    cache = VersionedCache(expand)
    for name, version in (("a", 1), ("a", 2), ("b", 1), ("a", "1")):
        assert cache.get(name, version, json.dumps([name]), published=True) == (name,)
    assert len(expand.calls) == len(cache) == 4


def test_nobody_can_change_the_shared_object():
    expand = Expander()
    cache = VersionedCache(expand)
    shared = cache.get("doc", 1, TEXT, published=True)
    with pytest.raises(TypeError):
        shared["a"] = 1
    with pytest.raises(TypeError):
        del shared["c"]
    with pytest.raises(TypeError):
        shared["a"][0] = 5
    with pytest.raises(TypeError):
        shared["a"][1]["b"] = 5
    with pytest.raises(AttributeError):
        shared["a"][1]["b"].append(4)
    expand.last["a"][1]["b"].append(4)  # whoever kept the original cannot either
    expand.last["new"] = 1
    assert thaw(cache.get("doc", 1, TEXT, published=True)) == json.loads(TEXT)


def test_the_usual_objects_belong_to_their_caller():
    cache = ExpandedEachTime(json.loads)
    one, two = (cache.get("doc", 1, TEXT, published=True) for _ in range(2))
    one["a"].clear()
    assert two == json.loads(TEXT)


def test_drafts_are_never_kept():
    expand = Expander()
    cache = VersionedCache(expand)
    assert cache.get("doc", 2, "[1]", published=False) == (1,)
    assert cache.get("doc", 2, "[2]", published=False) == (2,)
    assert len(cache) == 0
    assert cache.get("doc", 2, "[3]", published=True) == (3,)  # published now, for good
    assert cache.get("doc", 2, "[4]", published=False) == (4,)
    assert cache.get("doc", 2, "[3]", published=True) == (3,)
    assert len(expand.calls) == 4


def test_the_same_version_with_other_content_is_a_conflict():
    expand = Expander()
    cache = VersionedCache(expand)
    cache.get("doc", 1, TEXT, published=True)
    for other in ("[]", TEXT + " ", TEXT.encode()):
        with pytest.raises(VersionConflict, match="version 1 of 'doc'"):
            cache.get("doc", 1, other, published=True)
    assert len(expand.calls) == 1
    assert thaw(cache.get("doc", 1, TEXT, published=True)) == json.loads(TEXT)


def test_a_failure_is_not_kept():
    cache = VersionedCache(json.loads)
    with pytest.raises(json.JSONDecodeError):
        cache.get("doc", 1, "{", published=True)
    assert len(cache) == 0
    assert cache.get("doc", 1, "[1]", published=True) == (1,)


def test_what_cannot_be_protected_is_refused():
    cache = VersionedCache(lambda content: {"a": [bytearray(content)]})
    with pytest.raises(TypeError, match="bytearray cannot be made read-only"):
        cache.get("doc", 1, b"x", published=True)
    assert len(cache) == 0


def test_the_least_recently_used_version_goes():
    expand = Expander()
    cache = VersionedCache(expand, max_entries=2)
    for version in (1, 2, 1, 3, 1):
        cache.get("doc", version, "[]", published=True)
    assert len(cache) == 2 and len(expand.calls) == 3
    cache.get("doc", 2, "[]", published=True)
    assert len(expand.calls) == 4
    with pytest.raises(ValueError, match="max_entries"):
        VersionedCache(expand, max_entries=0)


@pytest.mark.parametrize(
    "value",
    [None, 1, 1.5, True, "x", b"x", [], {}, set(), [[]], {"a": {}}, {1: [{2}, {"x": [None]}]}],
)
def test_freeze_and_thaw_are_opposites(value):
    assert thaw(freeze(value)) == value
    assert type(thaw(freeze(value))) is type(value)


def test_two_threads_with_different_contents_cannot_both_be_right():
    both_expanding = threading.Barrier(2)

    def expand(content):
        both_expanding.wait(5)
        return [content]

    cache, results = VersionedCache(expand), {}

    def ask(content):
        try:
            results[content] = cache.get("doc", 1, content, published=True)
        except VersionConflict:
            results[content] = "conflict"

    threads = [threading.Thread(target=ask, args=(text,), daemon=True) for text in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert sorted(results) == ["a", "b"]
    assert list(results.values()).count("conflict") == 1


def test_two_threads_with_the_same_content_get_one_object():
    both_expanding = threading.Barrier(2)

    def expand(content):
        both_expanding.wait(5)
        return [content]

    cache, results = VersionedCache(expand), []
    threads = [
        threading.Thread(
            target=lambda: results.append(cache.get("doc", 1, "x", published=True)), daemon=True
        )
        for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert len(results) == 2 and results[0] is results[1]
