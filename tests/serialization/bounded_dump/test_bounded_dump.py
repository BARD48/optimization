import json
import random
from collections import OrderedDict, namedtuple

import pytest

from velopt.serialization.bounded_dump import baseline, dumps_limited, optimized

OPTIONS = [
    {},
    {"ensure_ascii": False},
    {"separators": (",", ":")},
    {"sort_keys": True},
    {"separators": ("", "")},
]


def random_value(pick, depth=0):
    kind = pick.randrange(10 if depth < 4 else 7)
    if kind < 3:
        return pick.choice(["", "a", '"\\', "é", "😀", "\x00", "long " * 20, "ç" * 40])
    if kind < 7:
        return pick.choice([None, True, False, 0, -1.5e300, 10**30, 0.1])
    if kind == 7:
        names = pick.sample(["", "a", "b", "é", "long name", '"'], pick.randrange(5))
        return {name: random_value(pick, depth + 1) for name in names}
    if kind == 8:
        return tuple(random_value(pick, depth + 1) for _ in range(pick.randrange(4)))
    return [random_value(pick, depth + 1) for _ in range(pick.randrange(9))]


@pytest.fixture
def nothing_is_small(monkeypatch):
    monkeypatch.setattr(optimized, "_is_small", lambda value, room: False)


@pytest.mark.parametrize("options", OPTIONS, ids=str)
def test_every_limit_gives_the_prefix_and_the_flag(options, nothing_is_small):
    pick = random.Random(7)
    for _ in range(60):
        value = random_value(pick)
        size = len(json.dumps(value, **options))
        around = {0, 1, 2, 3, size - 2, size - 1, size, size + 1, 10**6}
        for limit in {limit for limit in around if limit >= 0} | set(range(0, size, 7)):
            expected = baseline.dumps_limited(value, limit, **options)
            assert dumps_limited(value, limit, **options) == expected


def test_the_short_way_and_the_long_way_agree():
    for count in (10, 200, 990, 1010, 5000):
        value = [n % 7 for n in range(count)]
        for limit in (0, 5, count, 3 * count - 1, 3 * count, 3 * count + 1):
            assert dumps_limited(value, limit) == baseline.dumps_limited(value, limit)


def test_other_containers_and_names(nothing_is_small):
    pair = namedtuple("pair", "left right")
    values = [
        pair(1, [2, 3]),
        OrderedDict([("z", 1), ("a", OrderedDict())]),
        {1: "a", 2.5: "b", False: "c", None: ["d"], "1": "e"},
        {1: "x" * 50, 3: "y"},
    ]
    for value in values:
        for limit in range(len(json.dumps(value)) + 2):
            assert dumps_limited(value, limit) == baseline.dumps_limited(value, limit)


def test_a_default_hook():
    value = [{1, 2}, 3, [{4}] * 3000]
    for limit in (0, 1, 5, 9, 30, 100, 10**6):
        expected = baseline.dumps_limited(value, limit, default=sorted)
        assert dumps_limited(value, limit, default=sorted) == expected
    asked = []
    dumps_limited([object() for _ in range(5000)], 50, default=lambda o: asked.append(o) or "x")
    assert 0 < len(asked) <= 51


def test_only_the_start_of_a_large_value_is_touched():
    class Counted(list):
        steps = 0

        def __iter__(self):
            for item in super().__iter__():
                Counted.steps += 1
                yield item

    text, cut = dumps_limited(Counted(range(100_000)), 500)
    assert cut and text == json.dumps(list(range(300)))[:500]
    assert Counted.steps <= 501


def test_a_long_string_is_not_written_whole(monkeypatch):
    written = []
    dumps = json.dumps

    def recorded(value, **options):
        written.append(value)
        return dumps(value, **options)

    monkeypatch.setattr(optimized.json, "dumps", recorded)
    assert dumps_limited({"body": "x" * 10**6}, 20) == ('{"body": "xxxxxxxxxx', True)
    assert len(written[0]["body"]) <= 21


def test_faults_are_found_only_where_something_is_written():
    with pytest.raises(TypeError):
        dumps_limited([object()], 5)
    assert dumps_limited(["a" * 2000, object()], 5) == ('["aaa', True)
    loop = []
    loop.append(loop)
    with pytest.raises(ValueError, match="Circular"):
        json.dumps(loop)
    assert dumps_limited(["x" * 2000, loop], 20) == ('["' + "x" * 18, True)


def test_a_value_that_holds_itself_ends():
    loop = []
    loop += [loop, loop]
    assert dumps_limited(loop, 6) == ("[[[[[[", True)


def test_nesting_deeper_than_a_python_function_can_go():
    value = "x" * 3000
    for _ in range(1200):
        value = [value]
    try:
        expected = baseline.dumps_limited(value, 2000)
    except RecursionError:
        with pytest.raises(RecursionError):
            dumps_limited(value, 2000)
    else:
        assert dumps_limited(value, 2000) == expected


def test_a_negative_limit():
    with pytest.raises(ValueError, match="limit"):
        dumps_limited([], -1)


def test_the_value_is_not_changed():
    value = {"b": [1, {"c": "x" * 5000}], "a": (1, 2)}
    before = json.dumps(value)
    dumps_limited(value, 10, sort_keys=True)
    assert json.dumps(value) == before
