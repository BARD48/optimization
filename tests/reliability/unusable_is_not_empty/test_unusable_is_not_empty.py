import json
import logging

import pytest

from velopt.reliability.unusable_is_not_empty import (
    Empty,
    Ok,
    Unusable,
    UnusableAnswer,
    interpret,
    resolve,
)
from velopt.reliability.unusable_is_not_empty.baseline import items_or_nothing
from velopt.reliability.unusable_is_not_empty.benchmark import answers


def parse(raw):
    return json.loads(raw)["results"]


def raises(error):
    def broken(raw):
        raise error

    return broken


def test_the_three_cases():
    assert interpret('{"results": [1, 2]}', parse) == Ok((1, 2))
    assert interpret('{"results": []}', parse) == Empty()
    assert interpret('{"results": [1, 2', parse) == Unusable("JSONDecodeError")
    assert interpret('{"error": 1}', parse) == Unusable("KeyError")
    assert interpret("[1]", parse) == Unusable("TypeError")
    assert interpret("[" * 200_000, parse) == Unusable("RecursionError")


def test_the_same_items_as_the_usual_way_where_there_are_any():
    seen = set()
    for raw in answers(300):
        outcome = interpret(raw, parse)
        seen.add(type(outcome))
        items = list(outcome.items) if isinstance(outcome, Ok) else []
        assert items == items_or_nothing(raw, parse)
    assert seen == {Ok, Empty, Unusable}


def test_a_parser_can_name_its_reason():
    assert interpret("x", raises(UnusableAnswer("wrong version"))) == Unusable("wrong version")


@pytest.mark.parametrize(("value", "name"), [(None, "NoneType"), ("text", "str"), (b"", "bytes")])
def test_a_parser_that_returns_no_items_is_not_taken_for_empty(value, name):
    assert interpret("x", lambda raw: value) == Unusable(f"parser returned {name}")
    assert interpret("x", lambda raw: 5) == Unusable("TypeError")


def test_falsy_items_are_items():
    assert interpret("x", lambda raw: [None]) == Ok((None,))
    assert interpret("x", lambda raw: [0, ""]) == Ok((0, ""))


@pytest.mark.parametrize("error", [ConnectionError(), MemoryError(), KeyboardInterrupt()])
def test_what_is_not_the_answers_fault_reaches_the_caller(error):
    with pytest.raises(type(error)):
        interpret("x", raises(error))


@pytest.mark.parametrize("limit", [0, 1, 3])
def test_repairs_are_bounded_and_counted(limit):
    asked = []

    def repair(raw, reason):
        asked.append((raw, reason))
        return raw + "?"

    outcome = interpret("no", parse, repair=repair, max_repairs=limit)
    assert outcome == Unusable("JSONDecodeError", limit)
    assert asked == [("no" + "?" * n, "JSONDecodeError") for n in range(limit)]


def test_a_repair_that_works_is_counted_in_the_outcome():
    def close(raw, reason):
        return raw + "]}"

    assert interpret('{"results": [7', parse, repair=close, max_repairs=5) == Ok((7,), 1)
    assert interpret('{"results": [', parse, repair=close) == Empty(1)
    assert interpret('{"results": [7]}', parse, repair=close) == Ok((7,), 0)


def test_a_failing_repair_ends_the_attempts():
    outcome = interpret("x", parse, repair=lambda raw, reason: 1 / 0, max_repairs=9)
    assert outcome == Unusable("JSONDecodeError; repair failed with ZeroDivisionError", 1)
    for error in (MemoryError, KeyboardInterrupt):

        def stop(raw, reason, error=error):
            raise error

        with pytest.raises(error):
            interpret("x", parse, repair=stop)
    with pytest.raises(ValueError):
        interpret("x", parse, max_repairs=-1)


def test_no_content_gets_into_logs(caplog):
    raws = ['{"results": ["SECRET"]}', '{"results": ["SECRET', '{"SECRET": 1}', "SECRET"]
    for raw in raws:
        outcome = interpret(raw, parse)
        logging.getLogger("t").warning("%s %r", outcome, outcome)
    assert len(caplog.records) == 4 and "SECRET" not in caplog.text
    assert "ok, 1 items, 0 repairs" in caplog.text


def test_every_case_has_its_own_way_and_none_can_be_left_out():
    ways = {
        "ok": lambda items: ("ok", items),
        "empty": lambda: "empty",
        "unusable": lambda reason: ("unusable", reason),
    }
    assert resolve(Ok((1,)), **ways) == ("ok", (1,))
    assert resolve(Empty(), **ways) == "empty"
    assert resolve(Unusable("why"), **ways) == ("unusable", "why")
    for name in ways:
        with pytest.raises(TypeError, match=name):
            resolve(Ok((1,)), **{key: way for key, way in ways.items() if key != name})
    with pytest.raises(AssertionError):
        resolve([], **ways)
