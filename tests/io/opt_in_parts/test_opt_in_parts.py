import json
from itertools import combinations

import pytest

from velopt.io.opt_in_parts import UnknownPart, baseline, benchmark, requested_parts

ALWAYS = ("title", "total")
OPTIONAL = ("history", "drawing", "notes")


class Producer:
    """Builders that write down that they were called."""

    def __init__(self):
        self.built = []
        self.always = {name: self._builder(name) for name in ALWAYS}
        self.optional = {name: self._builder(name) for name in OPTIONAL}

    def _builder(self, name):
        def build():
            self.built.append(name)
            return name.upper()

        return build


SUBSETS = [names for size in range(4) for names in combinations(OPTIONAL, size)]


@pytest.mark.parametrize("names", SUBSETS)
def test_exactly_the_named_parts_are_built(names):
    for wanted in (names, reversed(names), [*names, *names], ",".join(names), set(names)):
        producer = Producer()
        answer = requested_parts(producer.always, producer.optional, wanted)
        expected = [*ALWAYS, *(name for name in OPTIONAL if name in names)]
        assert producer.built == expected
        assert list(answer.parts.items()) == [(name, name.upper()) for name in expected]
        assert answer.left_out == tuple(name for name in OPTIONAL if name not in names)
        everything = baseline.all_parts(producer.always, producer.optional, wanted).parts
        assert answer.parts == {name: everything[name] for name in expected}


def test_a_caller_that_names_nothing_gets_everything():
    producer = Producer()
    answer = requested_parts(producer.always, producer.optional)
    assert answer == baseline.all_parts(producer.always, producer.optional)
    assert answer.left_out == () and producer.built == [*ALWAYS, *OPTIONAL] * 2


@pytest.mark.parametrize("wanted", ["", " ", ",", " , ", (), [], [""], iter(())])
def test_an_empty_request_gets_the_light_parts(wanted):
    producer = Producer()
    requested_parts(producer.always, producer.optional, wanted)
    assert producer.built == list(ALWAYS)


def test_spaces_and_the_names_of_fixed_parts_do_no_harm():
    producer = Producer()
    requested_parts(producer.always, producer.optional, " notes , title,,total ")
    assert producer.built == [*ALWAYS, "notes"]


@pytest.mark.parametrize("wanted", ["histori", ["history", "secret"], "History", "history;notes"])
def test_a_wrong_name_is_refused_before_anything_is_built(wanted):
    producer = Producer()
    with pytest.raises(UnknownPart, match=r"^unknown: .*; parts to ask for: history, drawing, no"):
        requested_parts(producer.always, producer.optional, wanted)
    assert producer.built == [] and issubclass(UnknownPart, ValueError)


def test_a_part_cannot_be_in_both_groups():
    producer = Producer()
    with pytest.raises(ValueError, match="both always and optional: title"):
        requested_parts(producer.always, {**producer.optional, "title": str})
    assert producer.built == []


def test_there_may_be_no_parts_of_one_kind():
    assert requested_parts({}, {}).parts == {}
    assert requested_parts({"a": lambda: 1}, {}, "").parts == {"a": 1}
    assert requested_parts({}, {"a": lambda: 1}, "a").parts == {"a": 1}
    with pytest.raises(UnknownPart, match="parts to ask for: none"):
        requested_parts({"a": lambda: 1}, {}, "b")


def test_a_part_may_be_none_and_an_error_passes_through():
    def broken():
        raise KeyError("no such row")

    assert requested_parts({}, {"a": lambda: None}, "a").parts == {"a": None}
    with pytest.raises(KeyError, match="no such row"):
        requested_parts({}, {"a": broken}, "a")
    assert requested_parts({}, {"a": broken}, "").left_out == ("a",)


def test_the_benchmark_sends_less_and_the_callers_read_the_same():
    calls = benchmark.make(30, 5)
    everything, chosen = (variant.run(calls) for variant in benchmark.SUITE.variants)
    assert benchmark.SUITE.equivalent(everything, chosen)
    assert everything.parts == 30 * 5
    named = [5 if call.wanted is None else 2 + len(call.wanted) for call in calls]
    assert chosen.parts == sum(named) < everything.parts and chosen.sent < everything.sent
    assert json.dumps(chosen.read[0])
