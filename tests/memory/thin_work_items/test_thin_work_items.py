import copy
import pickle
import weakref
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import pytest

from velopt.memory.thin_work_items import ThinItem, UndeclaredField, thin
from velopt.memory.thin_work_items.baseline import whole


@dataclass
class Request:
    id: int
    text: Any
    body: Any = None


def by_key(item):
    return item["id"], item["text"]


def by_attribute(item):
    return item.id, item.text


def test_a_worker_gets_the_same_results_from_objects():
    items = [Request(n, f"text {n}", bytes(100)) for n in range(20)]
    queue = thin(items, ("text", "id"))
    assert [(i.position, by_attribute(i)) for i in queue] == [
        (at, by_attribute(item)) for at, item in whole(items)
    ]


def test_a_worker_gets_the_same_results_from_mappings():
    items = [{"id": n, "text": None, "body": 1} for n in range(20)]
    queue = thin(iter(items), ["id", "text"])
    assert [by_key(i) for i in queue] == [by_key(item) for _, item in whole(items)]
    assert [by_attribute(i) for i in queue] == [by_key(i) for i in queue]


def test_positions_survive_reordering():
    queue = thin([{"p": 3}, {"p": 1}, {"p": 2}], ["p"])
    assert [item.position for item in sorted(queue, key=lambda item: item.p)] == [1, 2, 0]


def test_the_originals_are_freed_while_the_queue_lives():
    watched = []

    def items():
        for n in range(3):
            request = Request(n, "text", bytes(1000))
            watched.append(weakref.ref(request))
            yield request
            del request
            assert all(ref() is None for ref in watched[:-1])

    queue = thin(items(), ("id",))
    assert len(queue) == 3 and all(ref() is None for ref in watched)


def test_values_are_the_same_objects():
    tags = ["a"]
    (item,) = thin([SimpleNamespace(tags=tags)], ["tags"])
    assert item.tags is tags and item["tags"] is tags


@pytest.mark.parametrize(
    "access",
    [
        lambda item: item.body,
        lambda item: item["body"],
        lambda item: getattr(item, "body", None),
        lambda item: hasattr(item, "body"),
        lambda item: item[0],
        list,
    ],
)
def test_an_undeclared_field_cannot_be_overlooked(access):
    (item,) = thin([Request(1, "text", b"body")], ("id", "text"))
    with pytest.raises(UndeclaredField, match="kept: id, text") as caught:
        access(item)
    assert not isinstance(caught.value, AttributeError | KeyError)


@pytest.mark.parametrize("bad", [{"id": 1}, SimpleNamespace(id=1)])
def test_an_item_that_lacks_a_field_is_reported_with_its_position(bad):
    with pytest.raises(ValueError, match=r"item 2 lacks a declared field: .*text"):
        thin([{"id": 0, "text": ""}, Request(1, ""), bad], ("id", "text"))


@pytest.mark.parametrize("fields", [(), ("a", "a"), ("_a",), ("position",), ("a", "__class__")])
def test_a_wrong_declaration_is_refused(fields):
    with pytest.raises(ValueError):
        thin([], fields)


def test_no_items_no_queue():
    assert thin([], ("id",)) == []


def test_a_thin_item_is_read_only_and_can_travel():
    (item,) = thin([{"id": 7, "text": "ışık"}], ("id", "text"))
    with pytest.raises(AttributeError):
        item.id = 8
    for protocol in range(2, pickle.HIGHEST_PROTOCOL + 1):
        twin = pickle.loads(pickle.dumps(item, protocol))
        assert type(twin) is ThinItem and by_key(twin) == (7, "ışık") and twin.position == 0
    assert by_key(copy.deepcopy(item)) == (7, "ışık")
    assert repr(item) == "ThinItem(0, id=7, text='ışık')"
