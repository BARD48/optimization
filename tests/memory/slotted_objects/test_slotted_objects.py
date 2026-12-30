import copy
import pickle
import weakref
from abc import ABC, abstractmethod
from dataclasses import asdict, astuple, dataclass, fields, replace
from typing import Generic, TypeVar

import pytest

from velopt.memory._held import allocated_by
from velopt.memory.slotted_objects import Reading, baseline, slotted_fields_missing

T = TypeVar("T")


def test_it_behaves_like_the_plain_class():
    for cls in (Reading, baseline.Reading):
        one, same, other = cls("s", 1.0, 2.0), cls("s", 1.0, 2.0), cls("s", 1.0, 2.0, valid=False)
        assert one == same and one != other and one is not same
        assert repr(one).endswith("Reading(sensor='s', at=1.0, value=2.0, valid=True)")
        assert asdict(one) == {"sensor": "s", "at": 1.0, "value": 2.0, "valid": True}
        assert replace(one, valid=False) == other
        assert one.later_than(0.5) and not one.later_than(1.0)
        one.value = 3.5
        assert astuple(one) == ("s", 1.0, 3.5, True)
        with pytest.raises(TypeError):
            hash(one)
    assert [f.name for f in fields(Reading)] == [f.name for f in fields(baseline.Reading)]


@pytest.mark.parametrize("protocol", range(2, pickle.HIGHEST_PROTOCOL + 1))
def test_it_pickles_and_copies(protocol):
    one = Reading("s", 1.0, None, valid=False)
    for twin in (pickle.loads(pickle.dumps(one, protocol)), copy.copy(one), copy.deepcopy(one)):
        assert twin == one and twin is not one and slotted_fields_missing(twin) == ()


def test_an_unknown_attribute_fails():
    one = Reading("s", 1.0, 2.0)
    with pytest.raises(AttributeError):
        one.vaule = 3
    with pytest.raises(AttributeError):
        _ = one.vaule
    baseline.Reading("s", 1.0, 2.0).vaule = 3  # the mistake slots catch


def test_no_weak_references_by_default():
    with pytest.raises(TypeError):
        weakref.ref(Reading("s", 1.0, 2.0))


class Slotted:
    __slots__ = ("a",)


class Child(Slotted):
    __slots__ = ("b",)


class Forgot(Slotted):
    pass


class BelowForgot(Forgot):
    __slots__ = ("c",)


class AskedForIt:
    __slots__ = ("__dict__", "a")


class Abstract(ABC):
    __slots__ = ()

    @abstractmethod
    def work(self): ...


class Concrete(Abstract, Generic[T]):
    __slots__ = ("a",)

    def work(self):
        return 1


class Failure(Exception):
    __slots__ = ("a",)


@dataclass(slots=True)
class OnPlainBase(baseline.Reading):
    extra: int = 0


@pytest.mark.parametrize(
    ("instance", "expected"),
    [
        (Slotted(), ()),
        (Child(), ()),
        (Concrete(), ()),
        (Reading("s", 1, 2), ()),
        (5, ()),
        (object(), ()),
        ([], ()),
        (Forgot(), ("Forgot",)),
        (BelowForgot(), ("Forgot",)),
        (AskedForIt(), ("AskedForIt",)),
        (Failure(), ("BaseException",)),
        (baseline.Reading("s", 1, 2), ("Reading",)),
        (OnPlainBase("s", 1, 2), ("Reading",)),
    ],
    ids=lambda value: type(value).__name__,
)
def test_the_class_that_brings_the_dictionary_back_is_named(instance, expected):
    assert slotted_fields_missing(instance) == expected
    assert hasattr(instance, "__dict__") == bool(expected)


def test_every_class_that_needs_repair_is_named():
    class First:
        pass

    class Second(First):
        pass

    assert slotted_fields_missing(Second()) == ("Second", "First")


def test_a_record_takes_less_memory():
    def many(cls):
        return allocated_by(lambda: [cls("s", 1.5, 2.5) for _ in range(500)])

    assert many(Reading) < many(baseline.Reading)
