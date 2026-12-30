import random

import pytest

from velopt.concurrency.no_progress_stop import NextStep, NoveltyGate, baseline, same_words

GO_ON, CHANGE, STOP = NextStep.GO_ON, NextStep.CHANGE, NextStep.STOP


def steps(gate, rounds):
    return [gate.round(results).step for results in rounds]


def test_it_stops_after_empty_rounds_in_a_row():
    gate = NoveltyGate(patience=2)
    rounds = [["a", "b"], ["b"], ["c"], ["a"], ["c", "b"]]
    assert steps(gate, rounds) == [GO_ON, GO_ON, GO_ON, GO_ON, STOP]
    assert gate.rounds == 5


def test_there_is_always_one_round_and_a_reason():
    report = NoveltyGate(patience=1).round([])
    assert (report.step, report.new, report.known) == (STOP, 0, 0)
    assert report.reason == "1 empty rounds in a row"
    assert NoveltyGate(patience=2).round([]).step is GO_ON


def test_a_change_of_strategy_comes_before_the_end():
    gate = NoveltyGate(patience=2, changes=2)
    seen = steps(gate, [["a"]] * 7)
    assert seen == [GO_ON, GO_ON, CHANGE, GO_ON, CHANGE, GO_ON, STOP]
    gate = NoveltyGate(patience=1, changes=1)
    assert steps(gate, [["a"], ["a"], ["b"], ["b"]]) == [GO_ON, CHANGE, GO_ON, STOP]


def test_the_limit_of_rounds_holds_whatever_is_found():
    gate = NoveltyGate(patience=5, most_rounds=3)
    reports = [gate.round([f"new {number}"]) for number in range(3)]
    assert [report.step for report in reports] == [GO_ON, GO_ON, STOP]
    assert "limit of 3" in reports[-1].reason


def test_a_little_that_is_new_can_be_too_little():
    gate = NoveltyGate(patience=1, least_new=3)
    assert gate.round("abc").step is GO_ON
    report = gate.round("abcde")
    assert (report.step, report.new, report.known) == (STOP, 2, 3)


def test_order_and_repetition_within_a_round_do_not_matter():
    results = [f"note {number}" for number in range(50)]
    first, second = NoveltyGate(patience=1), NoveltyGate(patience=1)
    first.round(results)
    second.round(results * 2)
    random.Random(1).shuffle(results)
    for gate in (first, second):
        report = gate.round(results)
        assert (report.new, report.known, report.step) == (0, 50, STOP)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Return within 14 days.", "  return WITHIN 14\ndays"),
        ("ab-cd (ef)", "ab cd ef"),
        ("Straße", "STRASSE"),
        ("caf\u00e9", "cafe\u0301"),
        ("a - b", "a b"),
        ("It is 5.", "it is 5"),
    ],
)
def test_other_spelling_is_the_same(one, other):
    assert same_words(one) == same_words(other)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("3.5 kg", "35 kg"),
        ("3.5", "3,5"),
        ("-3", "3"),
        ("at 10:30", "at 1030"),
        ("10\u00b2", "102"),
        ("1 2", "12"),
        ("5 %", "5"),
        ("C++", "C#"),
        ("dog bites man", "man bites dog"),
        ("!!", "??"),
        ("caf\u00e9", "cafe"),
    ],
)
def test_different_things_stay_different(one, other):
    assert same_words(one) != same_words(other)


@pytest.mark.parametrize("seed", range(5))
def test_different_numbers_never_become_equal(seed):
    pick = random.Random(seed)
    numbers = {
        pick.randrange(-(10**6), 10**6) / pick.choice((1, 10, 100, 1000)) for _ in range(500)
    }
    assert len({same_words(f"value: {number!r}, checked") for number in numbers}) == len(numbers)


def test_the_memory_is_bounded_and_forgetting_only_costs_rounds():
    gate = NoveltyGate(patience=1, remember=10)
    for number in range(100):
        assert gate.round([f"{number}", "steady"]).step is GO_ON
    assert len(gate._seen) == 10
    assert gate.round(["steady", "99"]).new == 0
    again = NoveltyGate(patience=1, remember=10)
    for number in range(50):
        again.round([str(number)])
    assert again.round(["0"]).step is GO_ON


@pytest.mark.parametrize("seed", range(20))
def test_random_rounds_agree_with_a_simple_model(seed):
    pick = random.Random(seed)
    patience, least = pick.randrange(1, 4), pick.randrange(1, 3)
    gate, seen, empty = NoveltyGate(patience=patience, least_new=least), set(), 0
    for _ in range(200):
        results = [str(pick.randrange(60)) for _ in range(pick.randrange(6))]
        new = len(set(results) - seen)
        seen.update(results)
        empty = 0 if new >= least else empty + 1
        report = gate.round(results)
        assert (report.new, report.known) == (new, len(set(results)) - new)
        assert report.step is (STOP if empty >= patience else GO_ON)
        if report.step is STOP:
            break


def test_other_things_than_texts():
    gate = NoveltyGate(patience=1, normal=lambda row: str(row["id"]))
    assert gate.round([{"id": 1, "seen": 5}]).new == 1
    assert gate.round([{"id": 1, "seen": 6}]).step is STOP


def test_a_round_that_fails_is_not_counted():
    gate = NoveltyGate(patience=1)
    with pytest.raises(TypeError):
        gate.round(["a", None])
    assert gate.rounds == 0 and gate.round(["a"]).new == 1


def test_the_usual_way_runs_all_rounds():
    assert steps(baseline.FixedRounds(4), [["a"]] * 4) == [GO_ON, GO_ON, GO_ON, STOP]


@pytest.mark.parametrize(
    "arguments",
    [{"patience": 0}, {"least_new": 0}, {"changes": -1}, {"most_rounds": 0}, {"remember": 0}],
)
def test_wrong_arguments(arguments):
    with pytest.raises(ValueError, match="at least"):
        NoveltyGate(**arguments)
