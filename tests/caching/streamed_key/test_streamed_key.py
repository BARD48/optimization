import copy
import random
import tracemalloc

import pytest

from velopt.caching.streamed_key import UnknownField, baseline, digest_fields
from velopt.caching.streamed_key.optimized import _PIECE

HARD = [
    None,
    "None",
    "",
    "N",
    True,
    False,
    1,
    1.0,
    "1",
    b"1",
    0,
    0.0,
    -1,
    [],
    {},
    [[]],
    [[], []],
    [""],
    ["", ""],
    ["a", "b"],
    ["ab"],
    ["a", ["b"]],
    [["a"], "b"],
    {"a": "b"},
    {"a": {"b": None}},
    {"ab": None},
    {"a": None, "b": None},
    "s1:a",
    ["s1:a"],
    2**80,
    float("nan"),
    float("inf"),
    "\ud800",
    "\u00e9",
    "e\u0301",
]


def key(value, **options):
    return digest_fields({"value": value}, ["value"], **options)


def test_different_values_have_different_keys():
    assert len({key(value) for value in HARD}) == len(HARD)


def test_a_missing_field_is_not_none():
    names = ["a", "b"]
    keys = {
        digest_fields(request, names)
        for request in ({}, {"a": None}, {"b": None}, {"a": None, "b": None}, {"a": "b"})
    }
    assert len(keys) == 5


def make(pick, depth=0):
    kind = pick.randrange(7 if depth < 3 else 5)
    if kind < 3:
        return "".join(pick.choices("ab:é", k=pick.randrange(8)))
    if kind == 3:
        return pick.choice((None, True, False, 1.5))
    if kind == 4:
        return pick.randrange(100)
    if kind == 5:
        return [make(pick, depth + 1) for _ in range(pick.randrange(5))]
    return {f"n{number}": make(pick, depth + 1) for number in range(pick.randrange(5))}


def reordered(value, pick):
    if isinstance(value, dict):
        items = [(name, reordered(item, pick)) for name, item in value.items()]
        pick.shuffle(items)
        return dict(items)
    if isinstance(value, list):
        return [reordered(item, pick) for item in value]
    return value


def test_keys_are_equal_exactly_when_the_usual_keys_are():
    pick = random.Random(11)
    names, ignored = ["a", "b", "c"], ["id"]
    ours, usual = {}, {}
    for number in range(400):
        request = {name: make(pick) for name in names}
        request["id"] = number
        for version in (request, reordered(request, pick)):
            new = digest_fields(version, names, ignored=ignored)
            old = baseline.digest_fields(version, names, ignored=ignored)
            ours.setdefault(new, set()).add(old)
            usual.setdefault(old, set()).add(new)
    assert all(len(group) == 1 for group in ours.values())
    assert all(len(group) == 1 for group in usual.values())
    assert len(ours) > 300


def test_every_relevant_change_changes_the_key_and_no_ignored_one_does():
    request = {"model": "m", "messages": [{"content": "x", "n": [1, 2]}], "id": 1, "at": 2.0}
    names, ignored = ("model", "messages"), ("id", "at", "absent")
    original = digest_fields(request, names, ignored=ignored)
    for path in (("model",), ("messages", 0, "content"), ("messages", 0, "n", 1)):
        changed = copy.deepcopy(request)
        place = changed
        for step in path[:-1]:
            place = place[step]
        place[path[-1]] = "changed"
        assert digest_fields(changed, names, ignored=ignored) != original
    assert digest_fields({**request, "id": 5, "at": None}, names, ignored=ignored) == original
    assert digest_fields(request, reversed(names), ignored=ignored) == original


def test_the_version_is_part_of_the_key():
    assert key("x") != key("x", version="2") != key("x", version="3")


def test_an_undeclared_field_stops_a_strict_key():
    request = {"a": 1, "new": 2, "newer": 3}
    with pytest.raises(UnknownField, match="new, newer"):
        digest_fields(request, ["a"])
    assert digest_fields(request, ["a"], strict=False) == digest_fields({"a": 1}, ["a"])


@pytest.mark.parametrize("length", [_PIECE - 1, _PIECE, _PIECE + 1, 3 * _PIECE + 7])
def test_long_texts_are_hashed_completely(length):
    long = "é" * length
    keys = {key(long), key(long[:-1] + "x"), key("x" + long[1:]), key(long + "x"), key(long[1:])}
    assert len(keys) == 5
    assert key(long) == key("".join(list(long)))


def test_no_copy_of_a_large_request_is_made():
    request = {"text": "x" * 5_000_000, "raw": bytes(5_000_000)}
    tracemalloc.start()
    try:
        digest_fields(request, ["text", "raw"])
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 500_000


def test_all_kinds_of_bytes_and_sequences_count_alike():
    raw = b"0123456789"
    assert key(raw) == key(bytearray(raw)) == key(memoryview(raw))
    assert key(raw[::2]) == key(memoryview(raw)[::2])
    assert key((1, "a")) == key([1, "a"])


@pytest.mark.parametrize("value", [object(), {1: "a"}, {"a": {b"b": 1}}, {1, 2}, 1j])
def test_other_types_are_refused(value):
    with pytest.raises(TypeError, match=r"cannot make a key|must be text"):
        key(value)


@pytest.mark.parametrize(
    ("relevant", "ignored"), [("model", ()), (("a",), "model"), (("a", "b"), ("b",))]
)
def test_wrong_names_are_refused(relevant, ignored):
    with pytest.raises(ValueError, match=r"collections of names|at once"):
        digest_fields({}, relevant, ignored=ignored)
