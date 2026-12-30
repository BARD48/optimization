import itertools
import random

import pytest

from velopt.caching.stable_fingerprint import Fingerprint, canonical, check_declaration
from velopt.caching.stable_fingerprint.benchmark import SUITE

DECLARED = Fingerprint(["a", "b"], {"c": False, "d": None}, ["workers"])
OLD = {"a": 1, "b": "x", "c": False, "d": None}


def test_new_options_at_their_reference_keep_the_old_digest():
    old = Fingerprint(["a", "b"]).of({"a": 1, "b": "x"})
    assert DECLARED.of(OLD) == old
    assert DECLARED.of({**OLD, "workers": 9}) == old
    assert DECLARED.original_digest({"a": 1, "b": "x"}) == old
    assert DECLARED.of({**OLD, "c": True}) != old
    assert DECLARED.of({**OLD, "d": 0}) != old
    assert DECLARED.of({**OLD, "a": 2}) != old


@pytest.mark.parametrize("value", [0, 0.0, None, "", "False", [], -0.0])
def test_only_the_reference_itself_counts_as_the_reference(value):
    assert DECLARED.of({**OLD, "c": value}) != DECLARED.of(OLD)


def test_kinds_are_not_mistaken_for_each_other():
    values = [None, True, False, 0, 1, 0.0, -0.0, 1.0, "1", "", b"1", [], [1], {}, set(), ["i", 1]]
    values += [["l", []], {"a": 1}, [["a", 1]], {"a"}, [[]], 10**6000]
    assert len({canonical(value) for value in values}) == len(values)


def test_order_does_not_matter_and_tuples_are_lists():
    assert canonical({"x": 1, "y": {"b": 2, "a": 1}}) == canonical({"y": {"a": 1, "b": 2}, "x": 1})
    assert canonical({3, 1, 2}) == canonical(frozenset([2, 3, 1]))
    assert canonical((1, (2,))) == canonical([1, [2]])
    assert canonical([1, 2]) != canonical([2, 1])


def test_names_are_part_of_the_digest():
    assert Fingerprint(["a"]).of({"a": 1}) != Fingerprint(["b"]).of({"b": 1})
    both = Fingerprint([], {"a": 0, "b": 0})
    assert both.of({"a": 1, "b": 0}) != both.of({"a": 0, "b": 1})


def test_different_settings_never_share_a_digest_input():
    draw = random.Random(3)
    atoms = [None, True, 0, 1, 1.0, "1", "a", [1], {"a": 1}, []]
    seen: dict[bytes, bytes] = {}
    for _ in range(3000):
        settings = {name: draw.choice(atoms) for name in ("a", "b", "c", "d")}
        payload, whole = DECLARED.payload(settings), canonical(settings)
        assert seen.setdefault(payload, whole) == whole


def test_exhaustive_over_two_later_options():
    fingerprint = Fingerprint([], {"c": 0, "d": 0})
    pairs = itertools.product([0, 1, None], repeat=2)
    assert len({fingerprint.of({"c": c, "d": d}) for c, d in pairs}) == 9


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), "\ud800\udc00", {"\udc00": 1}, [float("-inf")]],
)
def test_values_without_a_safe_encoding_are_refused(value):
    with pytest.raises(ValueError):
        canonical(value)


def test_cycles_and_foreign_types_are_refused():
    cycle: list[object] = []
    cycle.append(cycle)
    with pytest.raises(ValueError):
        canonical(cycle)

    class Number(int):
        pass

    for value in (object(), Number(1), {1: 2}, bytearray(b"x")):
        with pytest.raises(TypeError):
            canonical(value)


def test_unknown_and_missing_settings_are_errors():
    with pytest.raises(ValueError, match="undeclared settings: e"):
        DECLARED.of({**OLD, "e": 1})
    with pytest.raises(ValueError, match="missing settings: d"):
        DECLARED.of({"a": 1, "b": "x", "c": False})
    with pytest.raises(ValueError):
        DECLARED.original_digest({"a": 1})


def test_declaration_errors():
    with pytest.raises(ValueError):
        Fingerprint(["a"], {"a": 0})
    with pytest.raises(ValueError):
        Fingerprint(["a"], irrelevant=["a"])
    with pytest.raises(TypeError):
        Fingerprint("ab")


def test_the_reference_is_copied_when_declared():
    reference = [1]
    fingerprint = Fingerprint([], {"c": reference})
    reference.append(2)
    assert fingerprint.payload({"c": [1]}) == canonical({})


def test_the_helper_sees_drift():
    names = ["a", "b", "c", "d", "workers"]
    values = {"a": 1, "b": "x"}
    pin = DECLARED.original_digest(values)
    check_declaration(DECLARED, names, values, pin)
    with pytest.raises(AssertionError, match="new"):
        check_declaration(DECLARED, [*names, "new"], values, pin)
    with pytest.raises(AssertionError, match="workers"):
        check_declaration(DECLARED, names[:-1], values, pin)
    moved = Fingerprint(["a", "b", "c"], {"d": None}, ["workers"])
    with pytest.raises(AssertionError, match="changed"):
        check_declaration(moved, names, {**values, "c": False}, pin)


@pytest.mark.parametrize(("size", "fewer"), [("small", True), ("new-options-used", True)])
def test_the_releases_give_equal_outputs_with_less_work(size, fewer):
    data = SUITE.datasets[size]()
    usual, ours = (variant.run(data) for variant in SUITE.variants)
    assert ours.outputs == usual.outputs
    assert (ours.computed < usual.computed) is fewer
    if size == "new-options-used":  # only the release with the irrelevant option is saved
        assert usual.computed - ours.computed == data.documents
