import datetime
import json
import random
import threading
from decimal import Decimal

import pytest

from velopt.bench.data import records
from velopt.memory._held import held_bytes
from velopt.memory.compact_records import CompactRecords, RecordError
from velopt.memory.compact_records.baseline import plain_records

HARD = [
    {},
    [],
    None,
    0,
    "",
    {"a": {"b": {"c": [1, [2, [3, {}]]]}}, "none": None},
    {"yes": True, "one": 1, "float": 1.0, "big": 2**200, "small": -(2**70)},
    {1: "integer key", None: "none key", (1, 2): "tuple key"},
    {"tuple": (1, 2), "list": [1, 2], "set": {1, 2}, "bytes": b"\0\xff", "array": bytearray(b"x")},
    {"text": "naïve ışık 漢字 😀 \0 \ud800"},
    {"when": datetime.datetime(2020, 2, 29, tzinfo=datetime.UTC), "sum": Decimal("1.10")},
    "x" * 100_000,
]


def shape(value):
    """The value with every type spelled out, so that 1, True and 1.0 differ."""
    if isinstance(value, dict):
        return dict, [(shape(k), shape(v)) for k, v in value.items()]
    if isinstance(value, list | tuple):
        return type(value), [shape(item) for item in value]
    return type(value), value


def test_every_value_comes_back_with_its_type_and_order():
    compact = CompactRecords(HARD)
    assert [shape(record) for record in compact] == [shape(record) for record in HARD]
    assert [shape(compact[at]) for at in range(len(HARD))] == [shape(record) for record in HARD]


def test_infinity_and_nan_survive():
    ((infinite, nan),) = CompactRecords([(float("-inf"), float("nan"))])
    assert infinite == float("-inf") and nan != nan


def test_it_reads_like_the_list():
    rows = records(200)
    compact, plain = CompactRecords(iter(rows)), plain_records(iter(rows))
    assert len(compact) == len(plain) == 200
    assert list(compact) == plain and list(reversed(compact)) == plain[::-1]
    pick = random.Random(1)
    for _ in range(50):
        at = pick.randrange(-200, 200)
        assert compact[at] == plain[at]
        cut = slice(at, pick.randrange(-250, 250), pick.choice((None, 1, 3, -2)))
        assert compact[cut] == plain[cut]
    assert plain[3] in compact and {"id": -1} not in compact
    assert compact.index(plain[5]) == 5


@pytest.mark.parametrize("position", [3, -4, 10**9])
def test_a_position_outside_is_an_index_error(position):
    with pytest.raises(IndexError, match="among 3"):
        CompactRecords("abc")[position]


def test_empty():
    compact = CompactRecords([])
    assert len(compact) == 0 and list(compact) == [] and compact[:] == [] and not compact
    with pytest.raises(IndexError):
        compact[0]


def test_every_read_is_a_fresh_object():
    source = {"tags": ["a"]}
    compact = CompactRecords([source])
    source["tags"].append("changed before the read")
    first = compact[0]
    first["tags"].append("changed after the read")
    assert compact[0] == {"tags": ["a"]} and compact[0] is not compact[0]
    assert next(iter(compact)) == {"tags": ["a"]}


@pytest.mark.parametrize("bad", [lambda: None, threading.Lock(), (n for n in range(3))])
def test_a_value_that_cannot_be_encoded_is_named_at_build(bad):
    with pytest.raises(RecordError, match="record 2 ") as caught:
        CompactRecords([{}, {"fine": 1}, {"deep": [bad]}])
    assert caught.value.__cause__ is not None


def test_it_holds_less_than_the_objects():
    lines = [json.dumps({**row, "nested": {"id": row["id"]}}) for row in records(500)]
    plain = [json.loads(line) for line in lines]
    compact = CompactRecords(json.loads(line) for line in lines)
    assert held_bytes(compact) < held_bytes(plain) / 2
    assert compact.nbytes <= held_bytes(compact)
