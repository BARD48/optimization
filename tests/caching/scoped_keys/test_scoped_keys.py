import asyncio
import enum
import itertools
import random
from contextvars import ContextVar

import pytest

from velopt.caching.scoped_keys import NoScope, ScopedCache, scoped_key
from velopt.caching.scoped_keys.baseline import joined_key

SCOPE = {"tenant": "t"}
FIELDS = ("tenant", "role", "version")
ADMIN = {"tenant": "a", "role": "admin", "version": 1}

HARD = [
    (),
    ("",),
    ("", ""),
    (None,),
    ("None",),
    (True,),
    (1,),
    (1.0,),
    ("1",),
    (b"1",),
    (False,),
    (0,),
    (0.0,),
    (-0.0,),
    (-1,),
    (0x10,),
    ("a", "b:c"),
    ("a:b", "c"),
    ("a", "b", "c"),
    ("a:b:c",),
    ("ab", "c"),
    ("a", "bc"),
    (("a", "b"),),
    (["a", "b"],),
    ({"a", "b"},),
    ({"a": "b"},),
    ({"a": {"b": None}},),
    (("a",), "b"),
    ("a", ("b",)),
    ((), ()),
    (((), ()),),
    ("s1:a",),
    (b"s1:a",),
    ("ı",),
    ("i",),
    ("é",),
    ("e\u0301",),
    ("\ud800",),
    ("\x00",),
    (2**70,),
    (float("inf"),),
    (float("nan"),),
]


def test_no_two_different_keys_are_the_same():
    keys = [scoped_key(SCOPE, *parts) for parts in HARD]
    assert len(set(keys)) == len(HARD)


def test_the_joined_text_mixes_them_up():
    assert joined_key(SCOPE, "a", "b:c") == joined_key(SCOPE, "a:b", "c")
    assert joined_key(SCOPE, 1) == joined_key(SCOPE, "1")


def test_scope_and_parts_do_not_run_into_each_other():
    keys = {
        scoped_key({"tenant": "a"}, "b"),
        scoped_key({"tenant": "ab"}, ""),
        scoped_key({"tenant": "a", "b": ""}),
        scoped_key({"tenanta": "b"}),
        scoped_key({"tenant": 1}, "b"),
        scoped_key({"tenant": "1"}, "b"),
    }
    assert len(keys) == 6


def make(pick, depth=0):
    kind = pick.randrange(8 if depth < 3 else 5)
    if kind == 0:
        return pick.choice((None, True, False))
    if kind == 1:
        return pick.randint(-2, 2)
    if kind == 2:
        return float(pick.randint(-2, 2))
    if kind == 3:
        return "".join(pick.choices("a1:s", k=pick.randrange(4)))
    if kind == 4:
        return bytes(pick.choices(b"a1:s", k=pick.randrange(4)))
    items = [make(pick, depth + 1) for _ in range(pick.randrange(4))]
    if kind == 5:
        return items
    if kind == 6:
        return tuple(items)
    return {str(number): item for number, item in enumerate(items)}


def shape(value):
    """A description by other means than the encoding, for comparison."""
    if isinstance(value, dict):
        return ("dict", tuple(sorted((key, shape(item)) for key, item in value.items())))
    if isinstance(value, list | tuple):
        return (type(value).__name__, tuple(shape(item) for item in value))
    return (type(value).__name__, repr(value))


def test_random_values_have_equal_keys_exactly_when_they_are_equal():
    pick = random.Random(5)
    values = [make(pick) for _ in range(3000)]
    by_key, by_shape = {}, {}
    for value in values:
        by_key.setdefault(scoped_key(SCOPE, value), set()).add(shape(value))
        by_shape.setdefault(shape(value), set()).add(scoped_key(SCOPE, value))
    assert all(len(group) == 1 for group in itertools.chain(by_key.values(), by_shape.values()))
    assert len(by_key) > 500


def test_the_order_of_mappings_and_sets_does_not_matter():
    assert scoped_key({"a": 1, "b": 2}, {"x": 1, "y": 2}) == scoped_key(
        {"b": 2, "a": 1}, {"y": 2, "x": 1}
    )
    names = [str(number) for number in range(50)]
    assert scoped_key(SCOPE, set(names)) == scoped_key(SCOPE, frozenset(reversed(names)))


def test_an_enum_is_written_like_its_value():
    class Level(enum.IntEnum):
        HIGH = 3

    class Colour(str, enum.Enum):  # noqa: UP042  (its text is "Colour.RED", its value is not)
        RED = "red"

    assert scoped_key(SCOPE, Level.HIGH) == scoped_key(SCOPE, 3)
    assert scoped_key(SCOPE, Colour.RED) == scoped_key(SCOPE, "red")


@pytest.mark.parametrize("value", [object(), len, {1: object()}, [1j]])
def test_other_types_are_refused(value):
    with pytest.raises(TypeError, match="cannot hold"):
        scoped_key(SCOPE, value)


@pytest.mark.parametrize("scope", [{}, {"tenant": None}, {"tenant": "a", "role": None}])
def test_an_empty_scope_is_refused(scope):
    with pytest.raises(NoScope):
        scoped_key(scope, "k")


@pytest.mark.parametrize(
    "scope",
    [
        None,
        {},
        {"tenant": "a", "role": "admin"},
        {"tenant": "a", "role": "admin", "version": None},
        {**ADMIN, "region": "eu"},
    ],
)
def test_without_exactly_the_declared_scope_nothing_is_read_or_written(scope):
    store = {}
    cache = ScopedCache(store, fields=FIELDS, current=lambda: scope)
    for call in (lambda: cache.get("k"), lambda: cache.set("k", 1), lambda: cache.pop("k")):
        with pytest.raises(NoScope):
            call()
    assert store == {}


@pytest.mark.parametrize("change", [{"tenant": "b"}, {"role": "guest"}, {"version": 2}])
def test_another_scope_never_sees_the_value(change):
    current = [ADMIN]
    cache = ScopedCache({}, fields=FIELDS, current=lambda: current[0])
    cache.set(("report", 1), "secret")
    current[0] = {**ADMIN, **change}
    assert cache.get(("report", 1)) is None
    assert cache.pop(("report", 1), "nothing") == "nothing"
    cache.set(("report", 1), "other")
    current[0] = dict(reversed(ADMIN.items()))
    assert cache.pop(("report", 1)) == "secret"
    assert cache.get(("report", 1), "gone") == "gone"


def test_parallel_tasks_keep_to_their_own_scope():
    scope = ContextVar("scope", default=None)
    cache = ScopedCache({}, fields=FIELDS, current=scope.get)

    async def request(tenant):
        scope.set({**ADMIN, "tenant": tenant})
        assert cache.get("me") is None
        cache.set("me", tenant)
        await asyncio.sleep(0)
        return cache.get("me")

    async def main():
        return await asyncio.gather(*(request(tenant) for tenant in range(20)))

    assert asyncio.run(main()) == list(range(20))


@pytest.mark.parametrize("fields", [(), ("a", "a")])
def test_wrong_fields_are_refused(fields):
    with pytest.raises(ValueError, match="fields"):
        ScopedCache({}, fields=fields, current=dict)
