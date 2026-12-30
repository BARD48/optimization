import gc
import sys
import threading
import weakref
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.memory.shared_strings import StringPool
from velopt.memory.shared_strings.baseline import NoPool


def fresh(text):
    """An equal string that is a new object."""
    return "".join([text[:1], text[1:]])


def test_equal_values_become_one_object():
    pool = StringPool()
    first, second = fresh("a city"), fresh("a city")
    assert first is not second
    assert pool.share(first) is first
    assert pool.share(second) is first
    assert NoPool().share(second) is second
    assert len(pool) == 1


@pytest.mark.parametrize(
    "value", ["", "a", "ışık 漢字 😀", "\0", "x" * 10_000, b"", b"\0\xff", b"xy"]
)
def test_the_value_never_changes(value):
    pool = StringPool()
    copy = value[:1] + value[1:]
    assert pool.share(value) == value
    assert pool.share(copy) == value and type(pool.share(copy)) is type(value)
    assert len(pool) == 1


def test_text_and_bytes_stay_apart():
    pool = StringPool()
    assert pool.share("same") == "same"
    assert pool.share(b"same") == b"same"
    assert len(pool) == 2


class Label(str):
    pass


@pytest.mark.parametrize("value", [None, 1, ["a"], ("a",), bytearray(b"a"), Label("a")])
def test_other_types_are_refused(value):
    with pytest.raises(TypeError, match=type(value).__name__):
        StringPool().share(value)


def test_a_full_table_still_answers_right_and_does_not_grow():
    pool = StringPool(max_entries=3)
    known = [pool.share(fresh(f"value {n}")) for n in range(3)]
    assert len(pool) == 3
    for n in range(3, 50):
        late = fresh(f"value {n}")
        assert pool.share(late) is late
    assert pool.share(b"late too") == b"late too"
    assert len(pool) == 3
    assert [pool.share(fresh(f"value {n}")) for n in range(3)] == known
    assert pool.share(fresh("value 1")) is known[1]


def test_a_table_must_have_room():
    with pytest.raises(ValueError):
        StringPool(max_entries=0)


def test_dropping_the_pool_drops_its_references():
    pool, value = StringPool(), fresh("held by the pool")
    before = sys.getrefcount(value)
    pool.share(value)
    assert sys.getrefcount(value) > before
    gone = weakref.ref(pool)
    del pool
    gc.collect()
    assert gone() is None
    assert sys.getrefcount(value) == before


def test_threads_agree_on_one_object_and_the_bound_holds():
    pool, workers = StringPool(max_entries=40), 8
    together = threading.Barrier(workers, timeout=5)

    def work(_):
        together.wait()
        return [pool.share(fresh(f"value {n}")) for n in range(200)]

    with ThreadPoolExecutor(workers) as threads:
        results = list(threads.map(work, range(workers), timeout=10))
    assert len(pool) == 40
    assert all(result == results[0] for result in results)
    shared = sum(len({id(result[n]) for result in results}) == 1 for n in range(200))
    assert shared == 40
