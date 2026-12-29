import gc
import json
import random
import tracemalloc
import weakref

import pytest

from velopt.serialization.shrink_while_parsing import Kind, UnknownShape, baseline, loads_shrunk

KINDS = [
    Kind(lambda found: ("pair", found["a"], found["b"]), keys=["a", "b"]),
    Kind(lambda found: found["c"], keys=["c"], optional=["d"]),
    Kind(lambda found: ("marked", found.get("a")), marker=("type", "x")),
]


def document(draw, depth=0):
    """JSON text written by hand, so that names can repeat within one object."""
    choice = draw.randrange(7 if depth < 3 else 4)
    if choice < 4:
        return draw.choice(["1", '"x"', '"y"', "null", "2.5", "true", '"é"'])
    if choice == 4:
        return "[" + ",".join(document(draw, depth + 1) for _ in range(draw.randrange(4))) + "]"
    names = draw.choices(["a", "b", "c", "d", "e", "type"], k=draw.randrange(4))
    return "{" + ",".join(f'"{n}":{document(draw, depth + 1)}' for n in names) + "}"


def test_random_documents_give_what_decoding_first_gives():
    # "type" is no key of any kind here, so no kinds overlap.
    draw = random.Random(3)
    for _ in range(3000):
        text = document(draw)
        assert loads_shrunk(text, KINDS) == baseline.loads_shrunk(text, KINDS), text
        assert loads_shrunk(text.encode(), KINDS) == loads_shrunk(text, KINDS)


def test_a_repeated_name_counts_with_its_last_value():
    text = '{"a": 1, "b": 2, "a": {"c": 3, "c": 4}}'
    assert loads_shrunk(text, KINDS) == ("pair", 4, 2)
    marked = '{"type": "y", "type": "x", "a": 5}'
    assert loads_shrunk(marked, KINDS) == ("marked", 5)


@pytest.mark.parametrize("word", ['["x"]', '{"e": 1}', "1", "null"])
def test_a_marker_member_of_another_type_is_no_marker(word):
    text = f'{{"type": {word}}}'
    assert loads_shrunk(text, KINDS) == json.loads(text)


def test_unknown_shapes_are_kept_or_refused():
    text = '[{"a": 1}, {"a": 1, "b": 2, "more": 3}]'
    assert loads_shrunk(text, KINDS) == json.loads(text)
    with pytest.raises(UnknownShape, match="'a'"):
        loads_shrunk(text, KINDS, unknown="refuse")
    assert loads_shrunk('[{"c": 1}, {"c": 2, "d": 0}]', KINDS, unknown="refuse") == [1, 2]
    # Also inside a value that a repeated name then overwrites.
    with pytest.raises(UnknownShape):
        loads_shrunk('{"c": {"zz": 1}, "c": 2}', KINDS, unknown="refuse")


@pytest.mark.parametrize(
    "kinds",
    [
        [Kind(len, keys=["a"]), Kind(len, keys=["a"])],
        [Kind(len, keys=["a"], optional=["b"]), Kind(len, keys=["b"], optional=["a"])],
        [Kind(len, marker=("type", "x")), Kind(len, marker=("type", "x"))],
        [Kind(len, marker=("type", "x")), Kind(len, marker=("sort", "y"))],
        [Kind(len, marker=("type", "x")), Kind(len, keys=["type", "a"])],
    ],
)
def test_overlapping_kinds_are_refused(kinds):
    with pytest.raises(ValueError):
        loads_shrunk("1", kinds)


def test_kinds_that_cannot_overlap_are_accepted():
    kinds = [Kind(len, keys=["a"], optional=["b"]), Kind(len, keys=["a", "c"])]
    assert loads_shrunk('[{"a":1,"b":2}, {"a":1,"c":2}]', kinds) == [2, 2]


def test_bad_declarations():
    with pytest.raises(ValueError):
        Kind(len)
    with pytest.raises(ValueError):
        Kind(len, keys=["a"], marker=("a", "b"))
    with pytest.raises(TypeError):
        Kind(len, keys="ab")
    with pytest.raises(ValueError):
        loads_shrunk("1", [], unknown="drop")


def test_errors_come_through():
    with pytest.raises(json.JSONDecodeError):
        loads_shrunk('{"c": 1', KINDS)
    with pytest.raises(KeyError):
        loads_shrunk('{"c": 1}', [Kind(lambda found: found["missing"], keys=["c"])])
    with pytest.raises(UnicodeDecodeError):
        loads_shrunk(b'"\xff"', KINDS)


class Bytes(bytearray):
    """A bytearray that can be watched."""


def test_bytes_nobody_else_holds_are_freed_before_parsing():
    seen = []
    watch = []

    def make():
        data = Bytes(b'{"c": 1}')
        watch.append(weakref.ref(data))
        return data

    def shrink(found):
        gc.collect()
        seen.append(watch[0]() is None)
        return found["c"]

    # Not inside ``assert``: its rewriting would keep a reference to the argument.
    result = loads_shrunk(make(), [Kind(shrink, keys=["c"])])
    assert result == 1
    assert seen == [True]


def test_the_peak_is_a_fraction_of_decoding_first():
    text = json.dumps([{"c": n % 7, "d": {"box": [n + 0.5] * 4, "n": str(n)}} for n in range(3000)])
    kinds = [Kind(lambda found: found["c"], keys=["c", "d"])]

    def peak(load):
        tracemalloc.start()
        try:
            result = load(text, kinds)
            return result, tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    small, small_peak = peak(loads_shrunk)
    full, full_peak = peak(baseline.loads_shrunk)
    assert small == full
    assert small_peak * 3 < full_peak
